import hashlib
import json
import math

from .store import connect
from .telemetry import span


DIMENSIONS = 1536


def vector_literal(values):
    if len(values) != DIMENSIONS or not all(math.isfinite(value) for value in values):
        raise ValueError('Expected the native 1536 values from the Ada-002 deployment')
    return '[' + ','.join(map(str, values)) + ']'


class Retrieval:
    def __init__(self, corpus, fingerprint, client, model):
        self.client = client
        self.model = model
        self.corpus = corpus
        self.scope = hashlib.sha256(json.dumps([fingerprint, corpus.document, str(client.base_url), model, DIMENSIONS]).encode()).hexdigest()
        self.prepared = False

    def embed(self, texts):
        with span('retrieval.embed', **{'gen_ai.request.model': self.model, 'app.batch.size': len(texts)}):
            points = self.client.embeddings.create(model=self.model, input=texts)
        if len(points.data) != len(texts) or sorted(row.index for row in points.data) != list(range(len(texts))):
            raise ValueError('Incomplete embeddings response')
        return [vector_literal(row.embedding) for row in sorted(points.data, key=lambda row: row.index)]

    def prepare(self):
        if self.prepared:
            return
        records = self.corpus.records
        with connect() as conn:
            conn.execute('CREATE EXTENSION IF NOT EXISTS vector')
            conn.execute('''CREATE TABLE IF NOT EXISTS lab_passages (
                scope text NOT NULL, id text NOT NULL, passage text NOT NULL, embedding vector(1536),
                PRIMARY KEY (scope,id))''')
            conn.execute('''CREATE TABLE IF NOT EXISTS lab_edges (
                scope text NOT NULL, source text NOT NULL, relation text NOT NULL, target text NOT NULL,
                evidence text NOT NULL, PRIMARY KEY (scope,source,relation,target))''')
            edges = [(edge['source'], edge['relation'], edge['target'], edge['source']) for edge in self.corpus.edges]
            for record in records.values():
                if record['kind'] != 'control_register':
                    continue
                cells = record['text'].split('\t')
                if len(cells) == 6 and cells[0] == record['id']:
                    edges.extend([(record['id'], 'runs_in', 'system:' + cells[3], record['id']),
                                  (record['id'], 'owned_by', 'owner:' + cells[4], record['id'])])
            with conn.cursor() as cursor:
                cursor.executemany('INSERT INTO lab_edges VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                                   [(self.scope, *edge) for edge in edges])
        self.prepared = True

    def neighbors(self, node):
        self.prepare()
        with connect() as conn:
            return conn.execute('''SELECT source,relation,target,evidence FROM lab_edges
                WHERE scope=%s AND (source=%s OR target=%s) ORDER BY source,relation,target LIMIT 24''',
                                (self.scope, node, node)).fetchall()

    def search(self, query):
        return [{key: hit[key] for key in ('id', 'document', 'locator')} for hit in self.search_ranked(query)]

    def search_ranked(self, query):
        with span('retrieval.hybrid_search', kind='rag') as current:
            rows = self._rank(query)
            current.set_attribute('app.retrieval.candidates', len(rows))
            current.set_attribute('app.retrieval.method', 'rrf-60')
            return [{**{key: self.corpus.records[row['id']][key] for key in ('id', 'document', 'locator')},
                     'semantic_rank': row['semantic_rank'], 'keyword_rank': row['keyword_rank'],
                     'rrf': float(row['rrf'])} for row in rows]

    def _rank(self, query):
        self.prepare()
        records = [record for record in self.corpus.records.values() if record['kind'] != 'circular']
        with connect() as conn:
            present = {row['id'] for row in conn.execute('SELECT id FROM lab_passages WHERE scope=%s', (self.scope,))}
        missing = [row for row in records if row['id'] not in present]
        if missing:
            vectors = self.embed([row['text'] for row in missing])
            with connect() as conn, conn.cursor() as cursor:
                cursor.executemany('INSERT INTO lab_passages VALUES (%s,%s,%s,%s::vector) ON CONFLICT DO NOTHING',
                                   [(self.scope, row['id'], row['text'], vector) for row, vector in zip(missing, vectors)])
        query_vector = self.embed([query])[0]
        with connect() as conn:
            return conn.execute('''WITH ranked AS (SELECT id,
                row_number() OVER (ORDER BY embedding <=> %s::vector,id) AS semantic_rank,
                ts_rank_cd(to_tsvector('english',passage),plainto_tsquery('english',%s)) AS lexical
                FROM lab_passages WHERE scope=%s), fused AS (SELECT *,
                rank() OVER (ORDER BY lexical DESC) AS keyword_rank FROM ranked)
                SELECT id, semantic_rank, CASE WHEN lexical>0 THEN keyword_rank END AS keyword_rank,
                1.0/(60+semantic_rank) + CASE WHEN lexical>0 THEN 1.0/(60+keyword_rank) ELSE 0 END AS rrf
                FROM fused ORDER BY rrf DESC, id LIMIT 5''',
                                (query_vector, query, self.scope)).fetchall()
