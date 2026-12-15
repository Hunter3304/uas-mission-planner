"""Read only historical facility tags and explicit node references from the frozen PBF.

The wire decoding follows the frozen-extract decoder in doc/audits/phase2/osm_ids.py.
"""

import argparse
import json
import struct
import zlib
from hashlib import sha256
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from uas_planner.core.geodata import checksum, safe_file
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)


TAGS = {
    "level",
    "layer",
    "access",
    "foot",
    "entrance",
    "access:conditional",
    "foot:conditional",
}


def varint(data, position):
    value = 0
    for shift in range(0, 70, 7):
        byte = data[position]
        position += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, position
    raise ValueError("Invalid varint in frozen PBF.")


def fields(data):
    pos = 0
    while pos < len(data):
        key, pos = varint(data, pos)
        value, pos = varint(data, pos)
        if key & 7 == 2:
            end = pos + value
            if end > len(data):
                raise ValueError("Truncated frozen PBF field.")
            value, pos = data[pos:end], end
        elif key & 7 != 0:
            raise ValueError("Unexpected wire type in frozen PBF.")
        yield key >> 3, value


def packed(data):
    pos = 0
    while pos < len(data):
        value, pos = varint(data, pos)
        yield value


def deltas(data):
    value = 0
    for step in packed(data):
        value += (step >> 1) ^ -(step & 1)
        yield value


def dense_ids(data):
    # The bulk dense-node stream uses packed signed delta IDs.
    x = np.frombuffer(data, dtype="u1")
    if not len(x):
        return np.array([], dtype="int64")
    end = np.flatnonzero(x < 128)
    start = np.concatenate(([0], end[:-1] + 1))
    value = (x & 127).astype(np.int64)
    shift = np.arange(len(x)) - np.repeat(start, end - start + 1)
    unsigned = np.add.reduceat(value << (shift * 7), start)
    return ((unsigned >> 1) ^ -(unsigned & 1)).cumsum()


def groups(raw, *, default_coordinates=False, expected_sha256=None):
    observed = sha256() if expected_sha256 is not None else None
    with raw.open("rb") as stream:
        while header_size := stream.read(4):
            if len(header_size) != 4:
                raise ValueError("Truncated PBF blob header size.")
            size = struct.unpack(">I", header_size)[0]
            raw_header = stream.read(size)
            if len(raw_header) != size:
                raise ValueError("Truncated PBF blob header.")
            header = dict(fields(raw_header))
            blob = stream.read(header[3])
            if len(blob) != header[3]:
                raise ValueError("Truncated PBF blob.")
            if observed is not None:
                for chunk in (header_size, raw_header, blob):
                    observed.update(chunk)
            if header[1] != b"OSMData":
                continue
            fields_by_id = dict(fields(blob))
            payload = zlib.decompress(fields_by_id[3]) if 3 in fields_by_id else fields_by_id[1]
            block = list(fields(payload))
            if default_coordinates:
                config = dict(block)
                if config.get(17, 100) != 100 or config.get(19, 0) != 0 or config.get(20, 0) != 0:
                    raise ValueError(
                        "Topology decoder requires default PBF granularity and offsets."
                    )
            strings = next(value for key, value in block if key == 1)
            for key, group in block:
                if key == 2:
                    yield strings, group
    if observed is not None and observed.hexdigest() != expected_sha256:
        raise ValueError("PBF bytes read by the topology decoder differ from the input receipt.")


def selected_tags(vocab, keys, values):
    return {
        vocab[key]: vocab[value]
        for key, value in zip(keys, values, strict=True)
        if vocab[key] in TAGS
    }


def read_facilities(raw, wanted):
    found = {}
    target_nodes = np.array(sorted(wanted["node"]), dtype="int64")
    for strings, group in groups(raw):
        kind = group[0] >> 3
        if kind == 2:
            for field, raw_dense in fields(group):
                if field != 2:
                    raise ValueError("Unexpected mixed dense group.")
                row = dict(fields(raw_dense))
                ids = dense_ids(row[1])
                a, b = np.searchsorted(target_nodes, [ids[0], ids[-1] + 1])
                targets = target_nodes[a:b]
                if not len(targets):
                    continue
                vocab = [value.decode() for _, value in fields(strings)]
                kv = row.get(10, b"")
                ends = [-1, *np.flatnonzero(np.frombuffer(kv, dtype="u1") == 0)] if kv else []
                for i in np.searchsorted(ids, targets):
                    if ids[i] not in wanted["node"]:
                        continue
                    values = list(packed(kv[ends[i] + 1 : ends[i + 1]])) if ends else []
                    found[f"node/{ids[i]}"] = {
                        "tags": selected_tags(vocab, values[::2], values[1::2]),
                        "node_refs": [int(ids[i])],
                    }
        elif kind in (3, 4):
            label = "way" if kind == 3 else "relation"
            vocab = None
            for field, message in fields(group):
                if field != kind or message[0] != 8:
                    raise ValueError("Unexpected way/relation layout in frozen PBF.")
                osm_id, _ = varint(message, 1)
                if osm_id not in wanted[label]:
                    continue
                row = dict(fields(message))
                if vocab is None:
                    vocab = [value.decode() for _, value in fields(strings)]
                refs = deltas(row.get(8 if kind == 3 else 9, b""))
                if kind == 4:
                    refs = [
                        ref
                        for ref, role, member_type in zip(
                            refs,
                            packed(row.get(8, b"")),
                            packed(row.get(10, b"")),
                            strict=True,
                        )
                        if member_type == 0 and vocab[role] in {"entry", "entrance"}
                    ]
                found[f"{label}/{osm_id}"] = {
                    "tags": selected_tags(vocab, packed(row.get(2, b"")), packed(row.get(3, b""))),
                    "node_refs": list(refs),
                }
        elif kind == 1:
            raise ValueError("Frozen facility scanner expects dense PBF nodes.")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("study", "companion", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads((args.study / "study.json").read_bytes())
    (pbf,) = (path for path in manifest["osm_raw_paths"] if path.endswith(".pbf"))
    raw = safe_file(args.study, pbf)
    digest = checksum(raw)
    if {r["path"]: r["sha256"] for r in manifest["files"]}[pbf] != digest:
        raise ValueError("Frozen PBF checksum mismatch")
    companion_sha = checksum(args.companion)
    rows = pq.read_table(
        args.companion,
        columns=[
            "osm_element_type",
            "osm_id",
            "present_in_a1_as_destination",
            "snapped_a1_surface_node_id",
        ],
    ).to_pylist()
    wanted = {label: set() for label in ("node", "way", "relation")}
    for row in rows:
        if row["present_in_a1_as_destination"] and row["snapped_a1_surface_node_id"] is not None:
            wanted[row["osm_element_type"]].add(int(row["osm_id"]))
    found = read_facilities(raw, wanted)
    if checksum(raw) != digest or checksum(args.companion) != companion_sha:
        raise ValueError("A frozen input changed while reading facilities")
    counts = {label: len(ids) for label, ids in wanted.items()}
    result = {
        "pbf_sha256": digest,
        "facility_companion_sha256": companion_sha,
        "extractor_sha256": checksum(Path(__file__)),
        "requested": counts,
        "facilities": found,
    }
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, sort_keys=True, separators=(",", ":"), allow_nan=False)
        file.write("\n")
    print(f"Found source references for {len(found):,} of {sum(counts.values()):,} facilities.")


if __name__ == "__main__":
    main()
