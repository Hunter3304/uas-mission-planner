"""Resolve the web workflow's registered inputs and compatible artifact chain."""

import json
import re
import shutil
from importlib.resources import files
from pathlib import Path
from zipfile import ZipFile

from uas_planner.core.geodata import checksum, read_json
from uas_planner.pedestrian.artifacts.assignment import COLLECTION as ASSIGNMENTS
from uas_planner.pedestrian.artifacts.candidates import COLLECTION as CANDIDATES
from uas_planner.pedestrian.artifacts.exposure import COLLECTION as EXPOSURES
from uas_planner.pedestrian.destinations.attractiveness import COLLECTION as SCORES
from uas_planner.pedestrian.exposure.profile_package import load_profile_package
from uas_planner.pedestrian.exposure.profiles import MiTTimeProfile, profile_configuration
from uas_planner.storage.artifacts import staging_directory
from uas_planner.storage.logbook import atomic_text
from uas_planner.storage.provenance import read_manifest, verify_artifact

REFERENCE_A1 = "81d2878df96146cb656d016f12169f3d365e2ec2abbbbd7b9a8cd8049f2f5212"
REFERENCE_ZIP = "A1_Hannover_K20_S50_directed_v1.zip"
VERSION = re.compile(r"[0-9a-f]{64}")
E_MODELS = {"E0": "E0", "E0-B2": "E0", "E1-B2": "E1", "E2-B2": "E2"}
STAGES = ("H", "network", "A1", "attractiveness", "D", "E", "O")
PROJECT = Path(__file__).resolve().parents[4]
RATE_NAMES = ("osm-tag-mapping", "attraction-rates", "full-profile")


def rate_tables():
    return tuple(
        PROJECT / "doc" / "data-sources" / f"iteration-025-{name}.csv" for name in RATE_NAMES
    )


class PlanningInputs:
    def __init__(self, root, study):
        self.root = root.resolve()
        self.study = study
        self.logbook = self.root / ".logbuch"
        self.directory = self.root / ".regional-planning" / study.name
        self.study_hash = checksum(study / "study.json")
        config = self.directory / "inputs.json"
        self.config = read_json(config) if config.is_file() else {}
        if not isinstance(self.config, dict):
            raise ValueError("Planning inputs must be a JSON object.")
        version = self.config.get("a1_version", REFERENCE_A1)
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise ValueError("The configured A1 version must be a full artifact version.")

    @property
    def a1_version(self):
        if "a1_version" in self.config:
            return self.config["a1_version"]
        if self.reference_archive() or self.bundle(CANDIDATES, REFERENCE_A1):
            return REFERENCE_A1
        latest = self.directory / "source-a1.json"
        if latest.is_file():
            record = read_json(latest)
            if record["study_sha256"] == self.study_hash and self.bundle(
                CANDIDATES, record["version"]
            ):
                return record["version"]
        return REFERENCE_A1

    def remember_source_a1(self, version):
        self.directory.mkdir(parents=True, exist_ok=True)
        with atomic_text(self.directory / "source-a1.json") as stream:
            json.dump({"study_sha256": self.study_hash, "version": version}, stream)

    def local(self, relative):
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Planning inputs must be inside the registered data directory.")
        return path

    def configured(self, name):
        value = self.config.get(name)
        return self.local(value) if value else None

    def collection(self, name):
        return self.logbook / "artifacts" / name

    def bundle(self, collection, version):
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise ValueError("Invalid artifact version.")
        path = self.local(self.collection(collection) / version)
        if not path.is_dir() or not (path / "manifest.json").is_file():
            return None
        manifest, _ = read_manifest(path)
        if manifest.get("type") != collection or manifest.get("version") != version:
            raise ValueError(f"Wrong artifact type or version for {collection}/{version}.")
        return path, manifest

    def matching(self, collection, accept):
        for path in sorted(self.collection(collection).glob("*/manifest.json")):
            if not VERSION.fullmatch(path.parent.name):
                continue
            try:
                bundle = self.bundle(collection, path.parent.name)
            except (OSError, ValueError):
                continue
            if bundle is not None and accept(bundle[1]):
                yield bundle

    def profile(self, choice):
        if choice == "E0":
            return None, profile_configuration(MiTTimeProfile())
        selection = self.config.get("profiles", {}).get(choice)
        if not selection:
            raise ValueError(f"No {choice} timing package is registered.")
        path = self.local(selection["path"])
        package = load_profile_package(path, model=E_MODELS[choice])
        if package.receipt["manifest_sha256"] != selection["manifest_sha256"]:
            raise ValueError(f"The {choice} timing package differs from the registered checksum.")
        return path, package.receipt

    def resolve(self, choice, *, a1_version=None, reuse=True):
        """Return validated identities to inspect or reuse. Payload checks run on use."""
        if not reuse:
            self.profile(choice)
            return {}
        if a1_version is None:
            a1_version = self.a1_version
        profile = (
            profile_configuration(MiTTimeProfile())
            if choice == "E0"
            else {
                "manifest_sha256": self.config.get("profiles", {})
                .get(choice, {})
                .get("manifest_sha256")
            }
        )
        hashes = {path.name: checksum(path) for path in rate_tables()}
        scores = {
            entry["version"]
            for _, entry in self.matching(
                SCORES,
                lambda m: (
                    m.get("a1_version") == a1_version
                    and m.get("study_sha256") == self.study_hash
                    and m.get("profile") == "full_destination_scenario"
                    and m.get("scoring_rule") == "facility-based"
                    and m.get("implementation_version") == 3
                    and m.get("inputs") == hashes
                ),
            )
        }
        m4_hash = checksum(
            files("uas_planner.acquisition").joinpath("config", "distance_impedance.json")
        )

        def ancestry(source):
            return {
                "A1": a1_version,
                "H": source["upstream"]["H"]["artifact_version"],
                "network": source["walking_network"]["artifact_version"],
            }

        def assignment(source):
            upstream = source.get("upstream", {})
            model = source.get("model_history", [{}])[-1]
            config = model.get("parameters", {})
            score = upstream.get("destination_attractiveness", {})
            version = score.get("artifact_version")
            return (
                source.get("study_sha256") == self.study_hash
                and upstream.get("D.1", {}).get("artifact_version") == a1_version
                and isinstance(version, str)
                and VERSION.fullmatch(version)
                and (
                    version in scores
                    or (
                        score.get("profile") == "full_destination_scenario"
                        and score.get("implementation_version") == 3
                        and score.get("inputs") == hashes
                    )
                )
                and model.get("model") == "M4"
                and config.get("distance_decay_exponent") == 1.297
                and config.get("distance_decay_function") == "inverse_power"
                and config.get("distance_decay_config", {}).get("sha256") == m4_hash
            )

        for _, entry in self.matching(EXPOSURES, lambda m: True):
            source = entry.get("provenance", {})
            d = source.get("upstream", {}).get("D", {})
            d_source = d.get("provenance", {})
            model = source.get("model_history", [{}])[-1]
            timing = model.get("parameters", {}).get("time_profile", {})
            matches = (
                timing == profile
                if choice == "E0"
                else (
                    profile["manifest_sha256"] is not None
                    and timing.get("manifest_sha256") == profile["manifest_sha256"]
                )
            )
            if (
                matches
                and model.get("model") == E_MODELS[choice]
                and source.get("study_sha256") == self.study_hash
                and source.get("grid_key") == d_source.get("grid_key")
                and assignment(d_source)
            ):
                return {
                    **ancestry(d_source),
                    "E": entry["version"],
                    "D": d["artifact_version"],
                    "attractiveness": d_source["upstream"]["destination_attractiveness"][
                        "artifact_version"
                    ],
                }
        self.profile(choice)
        for _, entry in self.matching(ASSIGNMENTS, lambda m: assignment(m.get("provenance", {}))):
            source = entry["provenance"]
            return {
                **ancestry(source),
                "D": entry["version"],
                "attractiveness": source["upstream"]["destination_attractiveness"][
                    "artifact_version"
                ],
            }
        a1 = self.bundle(CANDIDATES, a1_version)
        if a1 is None:
            return {}
        provenance = a1[1]["provenance"]
        if provenance["study_sha256"] != self.study_hash:
            raise ValueError("The A1 artifact belongs to a different study.")
        result = ancestry(provenance)
        if scores:
            result["attractiveness"] = sorted(scores)[0]
        return result

    def reference_archive(self):
        path = self.configured("reference_archive") or self.directory / REFERENCE_ZIP
        return path if path.is_file() else None

    def reference_network_version(self, archive):
        with ZipFile(archive) as source:
            manifest = json.loads(source.read("manifest.json"))
        if manifest["version"] != REFERENCE_A1:
            raise ValueError("The configured ZIP is not the fixed Hannover reference A1.")
        return manifest["provenance"]["walking_network"]["artifact_version"]

    def import_reference(self):
        archive = self.reference_archive()
        if archive is None:
            raise ValueError(f"Register {REFERENCE_ZIP} or select Build from source.")
        receipt = verify_artifact(archive)
        if receipt["version"] != REFERENCE_A1:
            raise ValueError("The configured ZIP is not the fixed Hannover reference A1.")
        with staging_directory(self.logbook, CANDIDATES) as staging, ZipFile(archive) as source:
            manifest = json.loads(source.read("manifest.json"))
            for name in (
                "manifest.json",
                *manifest["files"],
                *manifest.get("lineage", {}).get("files", {}),
            ):
                if Path(name).name != name or "\\" in name:
                    raise ValueError("Unexpected path in the reference A1 archive.")
                with source.open(name) as original, (staging / name).open("wb") as target:
                    shutil.copyfileobj(original, target)
            verify_artifact(staging)
            target = self.collection(CANDIDATES) / REFERENCE_A1
            if not target.exists():
                staging.rename(target)
        return self.bundle(CANDIDATES, REFERENCE_A1)
