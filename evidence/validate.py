"""Validate this read-only fixture with Python 3.9+ and Poppler pdftotext."""

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def single_space(text):
    return " ".join(text.split())


class CircularHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fragment = None
        self.sections = {}
        self.block = None
        self.times = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "section":
            self.fragment = "#" + attributes["id"]
            self.sections[self.fragment] = []
        if self.fragment and tag in {"p", "h2"}:
            self.block = []
        if tag == "time":
            self.times.append(attributes["datetime"])

    def handle_data(self, data):
        if self.block is not None:
            self.block.append(data)

    def handle_endtag(self, tag):
        if self.block is not None and tag in {"h2", "p"}:
            self.sections[self.fragment].append("".join(self.block))
            self.block = None
        if tag == "section":
            self.fragment = None


def read_register(path):
    with ZipFile(path) as archive:
        def xml(member):
            return ElementTree.fromstring(archive.read(member))

        sheet, = xml("xl/workbook.xml").findall(".//{*}sheet")
        require(sheet.attrib["name"] == "Controls", "workbook sheet name")
        rel_id = next(value for key, value in sheet.attrib.items() if key.endswith("}id"))
        sheet_path, = [entry.attrib["Target"].lstrip("/") for entry in xml("xl/_rels/workbook.xml.rels") if entry.attrib["Id"] == rel_id]
        table = xml("xl/tables/table1.xml")
        require((table.get("name"), table.get("ref")) == ("FictionalControls", "A1:F4"), "workbook table")
        cells = {cell.get("r"): cell.findtext("{*}v") for cell in xml(sheet_path).findall(".//{*}c") if cell.get("t") == "str"}
        return [[cells[f"{col}{row}"] for col in "ABCDEF"] for row in range(1, 5)]


def inspect_source(artifact, path):
    doc = artifact["id"]
    dates = artifact["dates"]
    locators = artifact["locators"]
    expected, tables = {}, {}

    def add(node, location, text, **fields):
        expected[node] = dict(id=node, document=doc, locator=location, text=text, **fields)

    if path.suffix == ".pdf":
        for anchor in locators:
            page_num = str(anchor["page"])
            page = subprocess.check_output(["pdftotext", "-layout", "-enc", "UTF-8", "-f", page_num, "-l", page_num, str(path), "-"], encoding="utf-8")
            require(f"{dates['issued']} {dates['effective']}" in single_space(page), f"{doc}: date panel")
            section = re.search(rf"^{re.escape(anchor['anchor'])}\s*\n\s*{re.escape(anchor['heading'])}\s*\n(.+?)(?=\nDEMO-VA-\d+ §|\nSynthetic demo input\.)", page, re.M | re.S)
            require(section is not None, f"{doc}: PDF anchor {anchor['anchor']}")
            add(anchor["id"], f"p. {page_num}, {anchor['id'].split()[-1]}", single_space(section[1]), **dates)
    elif path.suffix == ".html":
        parser = CircularHTML()
        parser.feed(path.read_text(encoding="utf-8"))
        parser.close()
        require(parser.times == [dates["issued"], dates["effective"]], f"{doc}: HTML date panel")
        for anchor in locators:
            heading, *paragraphs = parser.sections[anchor["fragment"]]
            require(heading == anchor["heading"], f"{doc}: HTML heading")
            add(anchor["id"], f"{anchor['fragment']} ({anchor['id'].split()[-1]})", "\n\n".join(paragraphs), **dates)
    elif path.suffix == ".md":
        text = path.read_text(encoding="utf-8")
        metadata = next(line for line in text.splitlines() if line.startswith(f"| {doc} |"))
        approved = artifact["status"] == "approved"
        effective = dates["effective"] if approved else "None; not approved"
        date_field = "approved" if approved else "submitted"
        require([part.strip() for part in metadata.strip("|").split("|")] == [doc, artifact["version"], artifact["status"].title(), dates[date_field], effective], f"{doc}: policy metadata")
        for anchor in locators:
            section = re.search(rf"^##{{1,2}} {re.escape(anchor['heading'])}\n\n(.+?)(?=\n#|\Z)", text, re.M | re.S)
            require(section is not None, f"{doc}: handbook heading")
            node = anchor["policy_id"] if approved and " · P-" in anchor["heading"] else anchor["id"]
            fields = dict(kind="policy" if approved else "proposal", status=artifact["status"], effective=dates["effective"])
            if not approved:
                fields["submitted"] = dates["submitted"]
            add(node, f"v{artifact['version']} {anchor['heading']}", section[1].strip(), **fields)
    elif path.suffix == ".xlsx":
        for number, values in enumerate(read_register(path), 1):
            add(values[0] if number > 1 else doc + " header", f"Controls!A{number}:F{number}", "\t".join(values), kind="control" if number > 1 else "header")
    elif path.suffix == ".sqlite":
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
            for name, ddl in connection.execute("SELECT name, sql FROM main.sqlite_schema WHERE type='table'"):
                require(name in {"customer_contacts", "service_catalog"}, "unexpected sample table")
                node = "main." + name
                add(node, f"main.sqlite_schema: table {name}", ddl, kind="schema")
                columns = [row[1] for row in connection.execute(f"PRAGMA main.table_info('{name}')")]
                count, = connection.execute(f'SELECT COUNT(*) FROM main."{name}"').fetchone()
                tables[node] = (columns, count)
    else:
        raise ValueError(f"Unexpected artifact: {path.name}")
    return expected, tables


def check_index(index, expected):
    require(set(index) == {"clauses", "internal", "edges"} and all(isinstance(items, list) for items in index.values()), "runtime schema")
    nodes = {}
    for group in ("clauses", "internal"):
        for row in index[group]:
            node = row["id"]
            require(node not in nodes and node in expected, f"invalid or duplicate node: {node}")
            wanted = expected[node]
            require((group == "clauses") == ("issued" in wanted), f"{node}: wrong index group")
            normalized = dict(row)
            if wanted["locator"].startswith("p. "):
                normalized["text"] = single_space(row["text"])
            require(normalized == wanted, f"{node}: passage, locator or metadata differs from source")
            nodes[node] = row
    require(nodes.keys() == expected.keys(), "missing source passages")
    triples = set()
    for edge in index["edges"]:
        require(set(edge) == {"source", "relation", "target"}, "unexpected graph fields")
        source, relation, target = (edge[key] for key in ("source", "relation", "target"))
        triple = (source, relation, target)
        require(source in nodes and target in nodes and source != target and triple not in triples, f"bad edge: {triple}")
        passage = nodes[source]["text"]
        require(target in passage, f"{triple}: target not named by source")
        require(relation in {"amends_in_part", "withdraws_in_full", "references", "lists_policy"}, f"unsupported relation: {relation}")
        if relation == "lists_policy":
            require(passage.split("\t")[1] == target and nodes[target]["kind"] == "policy", f"{triple}: register link")
        elif relation == "amends_in_part":
            require(f"replaces only the 7-day removal deadline in {target}" in passage, f"{triple}: amendment scope")
        elif relation == "withdraws_in_full":
            require(f"Withdraws: {target}, Monthly bulletin notice, in full." in passage, f"{triple}: withdrawal scope")
        triples.add(triple)
    return nodes, triples


def active(duty, as_of):
    return duty["effective_from"] <= as_of and (duty["effective_until_exclusive"] is None or as_of < duty["effective_until_exclusive"])


def check_mapping(mapping, nodes):
    values = nodes[mapping["control_ref"]]["text"].split("\t")
    require([values[pos] for pos in (0, 1, 3, 4)] == [mapping[key] for key in ("control_ref", "policy_ref", "system", "owner")], f"control mapping: {values[0]}")
    require(nodes[mapping["policy_ref"]]["status"] == "approved", "mapped policy is not approved")


def check_evaluation(truth, memo, artifacts, nodes, edges, tables):
    quotes = re.findall(r"“([^”]+)” \[([^|\]]+) \| ([^\]]+)\]", memo)
    require(len(quotes) == memo.count("“") == memo.count("”") and quotes, "memo: unanchored quote")
    for text, node, locator in quotes:
        require(nodes[node]["locator"] == locator and text in nodes[node]["text"], f"memo: {node}: misattributed quote")
    duties = {entry["id"]: entry for entry in truth["obligations"]}
    for duty in duties.values():
        require(all(nodes[ref]["document"] in artifacts and "issued" in nodes[ref] for ref in duty["source_refs"]), "obligation source refs")
        primary = nodes[duty["source_refs"][0]]
        require(primary["effective"] == duty["effective_from"], "duty start date")
        check_mapping(duty["mapping"], nodes)
    for event in truth["lifecycle"]:
        clause = nodes[event["source_ref"]]
        require((event["source_ref"], event["relation"], event["target_ref"]) in edges, "lifecycle graph link")
        require(all(clause[key] == event[key] for key in ("issued", "effective")), "lifecycle dates")
        for key in event["ends"]:
            require(duties[key]["effective_until_exclusive"] == event["effective"], "lifecycle end")
        for key in event["starts"]:
            require(duties[key]["effective_from"] == event["effective"], "lifecycle start")
        for key in event["unchanged"]:
            require(duties[key]["effective_from"] < event["effective"] and active(duties[key], event["effective"]), "unaffected duty")
    for snap in truth["snapshots"]:
        issued = {doc for doc, item in artifacts.items() if item["kind"] == "circular" and item["dates"]["issued"] <= snap["as_of"]}
        require(issued == set(snap["issued_circulars"]), f"{snap['as_of']}: issued documents")
        require({key for key, duty in duties.items() if active(duty, snap["as_of"])} == set(snap["in_force"]), f"{snap['as_of']}: duties in force")
    for event in truth["illustrative_events_not_records"]:
        end = datetime.fromisoformat(event["termination_at"].replace("Z", "+00:00"))
        due = datetime.fromisoformat(event["due_by"].replace("Z", "+00:00"))
        duty = duties[event["obligation"]]
        require(active(duty, end.date().isoformat()) and end + timedelta(hours=duty["deadline"]["hours"]) == due, "illustrative deadline")
    notice = duties["monthly-notice"]
    for event in truth["notice_examples"]:
        first = int(event["notice_date"][-2:]) == notice["deadline"]["calendar_day"]
        require(event["externally_due"] == (first and active(notice, event["notice_date"])), "external notice date")
        require(first and event["internal_procedure_calls_for_post"] and nodes["P-31"]["effective"] <= event["notice_date"], "internal notice date")
    qa = truth["policy_qa"]
    check_mapping(qa["mapping"], nodes)
    require(all(nodes[ref]["status"] == "approved" and nodes[ref]["effective"] <= qa["as_of"] for ref in qa["approved_answer_refs"]), "Q&A answer authority")
    require(all(nodes[ref]["status"] == "pending" and nodes[ref]["effective"] is None for ref in qa["excluded_answer_refs"]), "pending status")
    for table in truth["schema_discovery"]["tables"]:
        fields = {field for key in ("contact_candidates", "possible_identifier_needs_context", "configuration_fields") for field in table.get(key, [])}
        columns, count = tables[table["ref"]]
        require(fields == set(columns) and count == table["row_count"] == 0, f"{table['ref']}: schema and aggregate count")
    return len(quotes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--originals", type=Path, help="Optionally byte-compare files against the upstream fictional sample directory")
    args = parser.parse_args()
    manifest = read_json("manifest.json")
    artifacts = {row["id"]: row for row in manifest["artifacts"]}
    require(len(artifacts) == len(manifest["artifacts"]) == 7, "document IDs / counts")
    expected, tables = {}, {}
    for artifact in artifacts.values():
        path = (ROOT / artifact["file"]).resolve()
        require(path.parent == ROOT / "sources" and digest(path) == artifact["sha256"], f"source checksum: {path.name}")
        if args.originals:
            require(path.read_bytes() == (args.originals / path.name).read_bytes(), f"copy differs: {path.name}")
        entries, schema = inspect_source(artifact, path)
        require(not (expected.keys() & entries.keys()), "duplicate source ID")
        expected.update(entries)
        tables.update(schema)
    index = read_json(manifest["runtime_index"])
    nodes, edges = check_index(index, expected)
    truth = read_json("evaluation/ground-truth.json")
    quote_count = check_evaluation(truth, (ROOT / "evaluation/officer-memo.md").read_text(encoding="utf-8"), artifacts, nodes, edges, tables)
    print(f"PASS: {len(artifacts)} source hashes; {len(index['clauses'])} clauses + {len(index['internal'])} internal passages checked at source; {len(edges)} source-backed graph edges; {quote_count} anchored memo quotes.")
    print(f"PASS: {len(truth['obligations'])} obligation versions and control mappings, {len(truth['snapshots'])} dated snapshots, 2 termination and 2 notice boundaries, approved/pending separation, 2 SQLite schemas and empty-table counts.")
    if args.originals:
        print("PASS: all seven sources byte-identical to supplied originals.")


if __name__ == "__main__":
    main()
