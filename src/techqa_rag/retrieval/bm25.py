import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from math import log1p

TOKEN_PATTERN = re.compile(r"[a-z0-9_]+")


def tokenize(text: str) -> list[str]:
    return TOKEN_PATTERN.findall(text.casefold())


@dataclass(frozen=True)
class SearchHit:
    chunk_id: str
    doc_id: str
    score: float


class BM25Index:
    def __init__(
        self,
        chunks: Iterable[tuple[str, str, str]],
        k1: float = 1.2,
        b: float = 0.75,
    ) -> None:
        """Build an index from (chunk_id, doc_id, text) rows."""
        self.chunk_ids: list[str] = []
        self.doc_ids: list[str] = []
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        lengths: list[int] = []

        for position, (chunk_id, doc_id, text) in enumerate(chunks):
            counts = Counter(tokenize(text))
            self.chunk_ids.append(chunk_id)
            self.doc_ids.append(doc_id)
            lengths.append(counts.total())

            for term, frequency in counts.items():
                self.postings[term].append((position, frequency))

        corpus_size = len(lengths)
        total_length = sum(lengths)
        if not total_length:
            raise ValueError("BM25 requires a corpus with at least one token.")

        average_length = total_length / corpus_size
        self.length_norms = [
            k1 * (1 - b + b * length / average_length) for length in lengths
        ]
        self.idf = {
            term: log1p((corpus_size - len(entries) + 0.5) / (len(entries) + 0.5))
            for term, entries in self.postings.items()
        }
        self.k1 = k1

    def search(self, query: str) -> list[SearchHit]:
        scores: dict[int, float] = defaultdict(float)

        for term in dict.fromkeys(tokenize(query)):
            entries = self.postings.get(term)
            if entries is None:
                continue

            for position, frequency in entries:
                scores[position] += (
                    self.idf[term]
                    * frequency
                    * (self.k1 + 1)
                    / (frequency + self.length_norms[position])
                )

        ranked_positions = sorted(
            scores, key=lambda position: (-scores[position], self.chunk_ids[position])
        )
        return [
            SearchHit(
                self.chunk_ids[position], self.doc_ids[position], scores[position]
            )
            for position in ranked_positions
        ]
