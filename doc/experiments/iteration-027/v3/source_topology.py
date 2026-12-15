"""Decode the actual PBF and reconcile its topology with the study road inventory."""

import json

import numpy as np
import pyogrio
from facility_refs import deltas, dense_ids, fields, groups, packed, varint
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)


POLICY_TAGS = {
    "highway",
    "foot",
    "access",
    "service",
    "sidewalk",
    "layer",
    "bridge",
    "tunnel",
    "covered",
    "indoor",
    "oneway:foot",
    "level",
}


def vocabulary(strings):
    return [value.decode() for _, value in fields(strings)]


def tags(vocab, keys, values):
    return {vocab[key]: vocab[value] for key, value in zip(keys, values, strict=True)}


def decode_ways(pbf, wanted, *, pbf_sha256):
    ways = {}
    for strings, group in groups(pbf, default_coordinates=True, expected_sha256=pbf_sha256):
        vocab = None
        for kind, blob in fields(group):
            if kind != 3:
                continue
            field, index = varint(blob, 0)
            if field != 8:
                raise ValueError("Unsupported PBF way encoding.")
            identifier, _ = varint(blob, index)
            if identifier not in wanted:
                continue
            key = str(identifier)
            if key in ways:
                raise ValueError(f"Duplicate selected PBF way {key}.")
            if vocab is None:
                vocab = vocabulary(strings)
            row = dict(fields(blob))
            way_tags = tags(vocab, packed(row.get(2, b"")), packed(row.get(3, b"")))
            ways[key] = [list(deltas(row.get(8, b""))), way_tags]
    if set(map(int, ways)) != wanted:
        raise ValueError("PBF does not contain every selected GeoPackage highway way.")
    return ways


def decode_nodes(pbf, wanted, *, pbf_sha256):
    targets = np.array(sorted(wanted), dtype="int64")
    nodes = {}
    for strings, group in groups(pbf, default_coordinates=True, expected_sha256=pbf_sha256):
        for kind, blob in fields(group):
            if kind == 1:
                raise ValueError("Topology decoder requires dense PBF nodes.")
            if kind != 2:
                continue
            row = dict(fields(blob))
            ids = dense_ids(row[1])
            if not len(ids):
                continue
            if (np.diff(ids) <= 0).any():
                raise ValueError("Dense PBF node IDs must increase within a block.")
            a, b = np.searchsorted(targets, (ids[0], ids[-1] + 1))
            candidates = targets[a:b]
            if not len(candidates):
                continue
            ix = np.searchsorted(ids, candidates)
            ix = ix[ids[ix] == candidates]
            ys, xs = dense_ids(row[8]), dense_ids(row[9])
            kv = row.get(10, b"")
            ends = np.flatnonzero(np.frombuffer(kv, dtype="u1") == 0) if kv else ()
            if len(xs) != len(ids) or len(ys) != len(ids) or (kv and len(ends) != len(ids)):
                raise ValueError("Dense PBF node coordinates or tag groups are incomplete.")
            vocab = vocabulary(strings) if kv else ()
            for j in ix:
                identifier = str(ids[j])
                if identifier in nodes:
                    raise ValueError(f"Duplicate selected PBF node {identifier}.")
                begin = ends[j - 1] + 1 if j and kv else 0
                values = list(packed(kv[begin : ends[j]])) if kv else []
                nodes[identifier] = [int(xs[j]), int(ys[j]), tags(vocab, values[::2], values[1::2])]
    if set(map(int, nodes)) != wanted:
        raise ValueError("PBF is missing nodes referenced by selected ways.")
    return nodes


def read_source_topology(pbf, gpkg, *, pbf_sha256):
    frame = pyogrio.read_dataframe(
        gpkg,
        columns=["osm_id", "tags_json"],
        where="""element_type='way' AND tags_json LIKE '%"highway"%'""",
    )
    frame = frame[frame.geom_type == "LineString"]
    wanted = set(map(int, frame.osm_id))
    if not wanted or len(wanted) != len(frame) or frame.crs is None or frame.crs.to_epsg() != 4326:
        raise ValueError("Expected distinct GeoPackage highway LineStrings in EPSG:4326.")
    try:
        ways = decode_ways(pbf, wanted, pbf_sha256=pbf_sha256)
        nodes = decode_nodes(
            pbf, {node for refs, _ in ways.values() for node in refs}, pbf_sha256=pbf_sha256
        )
    except (IndexError, KeyError) as exc:
        raise ValueError("Malformed or unsupported PBF topology.") from exc
    invalid = []

    for row in frame.itertuples(index=False):
        way = str(row.osm_id)
        refs, source_tags = ways[way]
        for (x, y), ref in zip(row.geometry.coords, refs, strict=True):
            if [round(x * 1e7), round(y * 1e7)] != nodes[str(ref)][:2]:
                raise ValueError(f"PBF geometry or reference order differs on way {way}.")
        saved_tags = json.loads(row.tags_json)
        if any(saved_tags.get(tag) != source_tags.get(tag) for tag in POLICY_TAGS):
            raise ValueError(f"PBF and GeoPackage policy tags differ on way {way}.")
        if not row.geometry.is_valid:
            invalid.append(("way", way, "invalid_geometry"))
    return {"source_ways": ways, "source_nodes": nodes, "decisions": sorted(invalid)}
