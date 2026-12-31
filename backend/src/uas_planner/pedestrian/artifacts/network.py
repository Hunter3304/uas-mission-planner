"""Read and validate a source-bound WP1 walking network bundle."""

from hashlib import sha256
from json import loads
from pathlib import Path

from uas_planner.core.geodata import safe_file
from uas_planner.pedestrian.network.access import WP1_ENDPOINT_POLICY, WP1_POLICY
from uas_planner.pedestrian.network.directed import decode_walking_graph
from uas_planner.pedestrian.network.inputs import GPKG
from uas_planner.storage.provenance import bundle_evidence, read_manifest, verify_artifact
from uas_planner.storage.walking_execution import remember_source
from uas_planner.storage.walking_lineage import GRAPH_FILE, NETWORK_CONTRACT, TOPOLOGY_FILE

remember_source(__file__)


def load_walking_network(path, study_sha256, study):
    """Verify the graph format and its source receipts before exposing it to routing."""
    path = Path(path).resolve()
    if not path.is_dir():
        raise ValueError("A1 requires a prospective WP1 walking network bundle directory.")
    verified = verify_artifact(path)
    bundle, manifest_sha256 = read_manifest(path)
    if bundle.get("contract") != NETWORK_CONTRACT or manifest_sha256 != verified["manifest_sha256"]:
        raise ValueError("A1 requires a verified prospective WP1 walking network bundle.")
    evidence = bundle_evidence("walking_network", path, bundle, manifest_sha256, exact=True)
    raw = safe_file(path, GRAPH_FILE).read_bytes()
    graph_sha256 = sha256(raw).hexdigest()
    if graph_sha256 != bundle["files"][GRAPH_FILE]["sha256"]:
        raise ValueError("WP1 walking graph changed during load.")
    artifact = loads(raw)
    manifest = artifact["manifest"]
    if (
        any(manifest.get(key) != value for key, value in bundle["provenance"].items())
        or manifest.get("topology_sha256") != bundle["files"][TOPOLOGY_FILE]["sha256"]
    ):
        raise ValueError("WP1 walking graph policy or source identity differs from its manifest.")
    if (
        manifest.get("policy") != WP1_POLICY
        or manifest.get("schema_version") != 4
        or manifest.get("endpoint_policy") != WP1_ENDPOINT_POLICY
        or manifest.get("crs") != "EPSG:25832"
    ):
        raise ValueError("A1 requires a WP1 directed walking graph with endpoint floor evidence.")
    pbf = [name for name in study.get("osm_raw_paths", ()) if name.endswith(".pbf")]
    receipts = {item["path"]: item["sha256"] for item in study["files"]}
    if (
        len(pbf) != 1
        or manifest.get("study_sha256") != study_sha256
        or manifest.get("gpkg_sha256") != receipts.get(GPKG)
        or manifest.get("pbf_sha256") != receipts.get(pbf[0])
        or not receipts.get(GPKG)
        or not receipts.get(pbf[0])
    ):
        raise ValueError("WP1 walking graph does not match the saved study and OSM receipts.")
    try:
        graph, access = decode_walking_graph(artifact)
    except (TypeError, KeyError) as exc:
        raise ValueError(f"Malformed WP1 walking graph: {exc}") from exc
    return (
        graph,
        access,
        evidence,
        {
            "graph_type": "source_id_directed_multigraph",
            "policy": WP1_POLICY,
            "endpoint_policy": WP1_ENDPOINT_POLICY,
            "sha256": graph_sha256,
            "artifact_version": bundle["version"],
            "manifest_sha256": manifest_sha256,
        },
    )
