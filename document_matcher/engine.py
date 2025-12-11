"""Core matching engine with Union-Find for transitive document matching."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from .models import Document, Sample, MatchResult, MatchingOutput


@dataclass
class MatchingConfig:
    """Configuration for the matching engine."""
    
    # Field names that should be excluded from matching (e.g., common values)
    excluded_fields: set[str] = field(default_factory=set)
    
    # Values that should be excluded from matching (e.g., "N/A", "Unknown")
    excluded_values: set[str] = field(default_factory=lambda: {
        "n/a", "na", "none", "null", "unknown", "-", "", "true", "false"
    })
    
    # Minimum length for a value to be considered for matching
    min_value_length: int = 2
    
    # Field names that are strong matching indicators (higher priority)
    strong_match_fields: set[str] = field(default_factory=lambda: {
        "invoice_number", "po_number", "order_number", "reference_number",
        "transaction_id", "tracking_number", "account_number"
    })
    
    # Field names that are weak matching indicators (common across samples)
    weak_match_fields: set[str] = field(default_factory=lambda: {
        "company_name", "vendor_name", "customer_name", "date", "currency"
    })
    
    # Require at least N matching values to consider documents related
    min_matching_values: int = 1
    
    # If True, weak field matches alone won't create document relationships
    require_strong_match_for_document_linking: bool = True
    
    # If True, normalize keys by removing separators (hyphens, underscores, spaces)
    # This allows "KEY-12345" to match "KEY12345" or "key 12345"
    normalize_key_formatting: bool = True
    
    def to_dict(self) -> dict[str, Any]:
        """Serialize config to dictionary."""
        return {
            "excluded_fields": list(self.excluded_fields),
            "excluded_values": list(self.excluded_values),
            "min_value_length": self.min_value_length,
            "strong_match_fields": list(self.strong_match_fields),
            "weak_match_fields": list(self.weak_match_fields),
            "min_matching_values": self.min_matching_values,
            "require_strong_match_for_document_linking": self.require_strong_match_for_document_linking,
            "normalize_key_formatting": self.normalize_key_formatting,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MatchingConfig:
        """Deserialize config from dictionary."""
        return cls(
            excluded_fields=set(data.get("excluded_fields", [])),
            excluded_values=set(data.get("excluded_values", [])),
            min_value_length=data.get("min_value_length", 2),
            strong_match_fields=set(data.get("strong_match_fields", [])),
            weak_match_fields=set(data.get("weak_match_fields", [])),
            min_matching_values=data.get("min_matching_values", 1),
            require_strong_match_for_document_linking=data.get(
                "require_strong_match_for_document_linking", True
            ),
            normalize_key_formatting=data.get("normalize_key_formatting", True),
        )


class UnionFind:
    """Union-Find data structure for grouping related documents."""
    
    def __init__(self) -> None:
        self._parent: dict[str, str] = {}
        self._rank: dict[str, int] = {}
    
    def find(self, x: str) -> str:
        """Find the root of the set containing x with path compression."""
        if x not in self._parent:
            self._parent[x] = x
            self._rank[x] = 0
        
        if self._parent[x] != x:
            self._parent[x] = self.find(self._parent[x])  # Path compression
        return self._parent[x]
    
    def union(self, x: str, y: str) -> None:
        """Union the sets containing x and y by rank."""
        root_x = self.find(x)
        root_y = self.find(y)
        
        if root_x == root_y:
            return
        
        # Union by rank
        if self._rank[root_x] < self._rank[root_y]:
            self._parent[root_x] = root_y
        elif self._rank[root_x] > self._rank[root_y]:
            self._parent[root_y] = root_x
        else:
            self._parent[root_y] = root_x
            self._rank[root_x] += 1
    
    def connected(self, x: str, y: str) -> bool:
        """Check if x and y are in the same set."""
        return self.find(x) == self.find(y)
    
    def get_groups(self) -> dict[str, set[str]]:
        """Get all groups as a dictionary from root to set of members."""
        groups: dict[str, set[str]] = defaultdict(set)
        for item in self._parent:
            root = self.find(item)
            groups[root].add(item)
        return dict(groups)


class MatchingEngine:
    """Engine for matching documents to samples."""
    
    def __init__(self, config: MatchingConfig | None = None) -> None:
        self.config = config or MatchingConfig()
        self._documents: dict[str, Document] = {}
        self._samples: dict[str, Sample] = {}
        self._value_index: dict[str, set[str]] = defaultdict(set)  # value -> doc_ids
        self._sample_value_index: dict[str, set[str]] = defaultdict(set)  # value -> sample_ids
        self._doc_field_values: dict[str, dict[str, set[str]]] = {}  # doc_id -> field_name -> values
    
    def add_document(self, document: Document) -> None:
        """Add a document to the engine and index its values."""
        self._documents[document.id] = document
        
        # Index values by field for this document
        field_values: dict[str, set[str]] = defaultdict(set)
        self._index_document_values(document.id, document.fields, "", field_values)
        self._doc_field_values[document.id] = dict(field_values)
    
    def _index_document_values(
        self, 
        doc_id: str, 
        obj: Any, 
        field_path: str,
        field_values: dict[str, set[str]]
    ) -> None:
        """Recursively index document values."""
        if isinstance(obj, dict):
            for key, value in obj.items():
                new_path = f"{field_path}.{key}" if field_path else key
                self._index_document_values(doc_id, value, new_path, field_values)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                new_path = f"{field_path}[{i}]"
                self._index_document_values(doc_id, item, new_path, field_values)
        elif obj is not None:
            str_val = str(obj).strip()
            normalized = self._normalize_value(str_val)
            
            if self._is_valid_value(normalized, field_path):
                self._value_index[normalized].add(doc_id)
                field_name = self._get_field_name(field_path)
                field_values[field_name].add(normalized)
    
    def _normalize_value(self, value: str) -> str:
        """Normalize a value for matching.
        
        Handles formatting differences like:
        - "KEY-12345" vs "KEY12345" vs "key 12345"
        - Case differences
        - Leading/trailing whitespace
        """
        # Basic normalization: lowercase, strip whitespace
        normalized = value.lower().strip()
        
        # Optional: normalize key-like values by removing common separators
        # This handles differences like "KEY-12345" vs "KEY12345"
        if self.config.normalize_key_formatting:
            # Remove hyphens, underscores, and spaces from the normalized value
            # This is aggressive but handles most key formatting variations
            import re
            normalized = re.sub(r'[-_\s]+', '', normalized)
        
        return normalized
    
    def _get_field_name(self, field_path: str) -> str:
        """Extract the base field name from a path."""
        # Remove array indices and get the last component
        import re
        clean_path = re.sub(r'\[\d+\]', '', field_path)
        parts = clean_path.split('.')
        return parts[-1] if parts else field_path
    
    def _is_valid_value(self, value: str, field_path: str) -> bool:
        """Check if a value should be used for matching."""
        if len(value) < self.config.min_value_length:
            return False
        
        if value in self.config.excluded_values:
            return False
        
        field_name = self._get_field_name(field_path)
        if field_name in self.config.excluded_fields:
            return False
        
        return True
    
    def _is_strong_match_value(self, doc_id: str, value: str) -> bool:
        """Check if a value comes from a strong match field."""
        field_values = self._doc_field_values.get(doc_id, {})
        for field_name, values in field_values.items():
            if value in values and field_name.lower() in self.config.strong_match_fields:
                return True
        return False
    
    def add_sample(self, sample: Sample) -> None:
        """Add a sample to the engine and index its values."""
        self._samples[sample.id] = sample
        
        for key, value in sample.description.fields.items():
            if value is not None:
                str_val = str(value).strip()
                normalized = self._normalize_value(str_val)
                
                if self._is_valid_value(normalized, key):
                    self._sample_value_index[normalized].add(sample.id)
    
    def remove_document(self, doc_id: str) -> bool:
        """Remove a document from the engine."""
        if doc_id not in self._documents:
            return False
        
        # Remove from value index
        for value, doc_ids in list(self._value_index.items()):
            doc_ids.discard(doc_id)
            if not doc_ids:
                del self._value_index[value]
        
        # Remove from field values index
        self._doc_field_values.pop(doc_id, None)
        
        del self._documents[doc_id]
        return True
    
    def remove_sample(self, sample_id: str) -> bool:
        """Remove a sample from the engine."""
        if sample_id not in self._samples:
            return False
        
        for value, sample_ids in list(self._sample_value_index.items()):
            sample_ids.discard(sample_id)
            if not sample_ids:
                del self._sample_value_index[value]
        
        del self._samples[sample_id]
        return True
    
    def find_matching_documents(self, doc_id: str) -> dict[str, list[str]]:
        """Find documents that share values with the given document.
        
        Returns: dict mapping document_id to list of shared values.
        """
        if doc_id not in self._documents:
            return {}
        
        document = self._documents[doc_id]
        doc_values = document.get_all_values()
        matches: dict[str, list[str]] = defaultdict(list)
        
        for value in doc_values:
            normalized = self._normalize_value(value)
            if normalized in self._value_index:
                for other_doc_id in self._value_index[normalized]:
                    if other_doc_id != doc_id:
                        matches[other_doc_id].append(normalized)
        
        return dict(matches)
    
    def find_matching_samples(self, doc_id: str) -> dict[str, list[str]]:
        """Find samples that share values with the given document.
        
        Returns: dict mapping sample_id to list of shared values.
        """
        if doc_id not in self._documents:
            return {}
        
        document = self._documents[doc_id]
        doc_values = document.get_all_values()
        matches: dict[str, list[str]] = defaultdict(list)
        
        for value in doc_values:
            normalized = self._normalize_value(value)
            if normalized in self._sample_value_index:
                for sample_id in self._sample_value_index[normalized]:
                    matches[sample_id].append(normalized)
        
        return dict(matches)
    
    def _compute_match_score(
        self, 
        sample_id: str, 
        matches: list[tuple[str, str]]
    ) -> tuple[int, int, int]:
        """Compute a score for a sample match to help resolve ambiguity.
        
        Returns: (strong_match_count, total_match_count, unique_doc_count)
        Higher is better. Tuple comparison gives priority to strong matches.
        """
        strong_count = 0
        unique_docs = set()
        
        for doc_id, value in matches:
            unique_docs.add(doc_id)
            if self._is_strong_match_value(doc_id, value):
                strong_count += 1
        
        return (strong_count, len(matches), len(unique_docs))
    
    def compute_matches(self) -> MatchingOutput:
        """Compute all document-to-sample matches with transitive grouping.
        
        Algorithm:
        1. Build document relationship graph using Union-Find (transitive closure)
        2. For each document group, find matching samples
        3. Assign document groups to samples based on matches
        4. Track ambiguous matches for transparency
        
        Ambiguity Resolution:
        - When a document group matches multiple samples, we pick the best match using:
          1. Strong field match count (highest priority)
          2. Total match count
          3. Unique document count in matches
        - Contested matches are tracked so downstream analysis knows about ambiguity
        """
        # Step 1: Build document groups using Union-Find
        uf = UnionFind()
        
        # Add all documents to union-find
        for doc_id in self._documents:
            uf.find(doc_id)  # Initialize
        
        # Union documents that share values
        for value, doc_ids in self._value_index.items():
            doc_list = list(doc_ids)
            if len(doc_list) > 1:
                # Check if this is a strong enough match to link documents
                should_link = not self.config.require_strong_match_for_document_linking
                
                if not should_link:
                    # Check if any document has this value in a strong match field
                    for doc_id in doc_list:
                        if self._is_strong_match_value(doc_id, value):
                            should_link = True
                            break
                
                if should_link:
                    for i in range(1, len(doc_list)):
                        uf.union(doc_list[0], doc_list[i])
        
        # Get document groups
        doc_groups = uf.get_groups()
        
        # Step 2: Match document groups to samples
        sample_to_docs: dict[str, set[str]] = defaultdict(set)
        sample_match_details: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
        # Track contested documents: sample_id -> {doc_id: (assigned_sample_id, matching_values)}
        sample_contested: dict[str, dict[str, tuple[str, list[str]]]] = defaultdict(dict)
        matched_docs: set[str] = set()
        
        for root, group_docs in doc_groups.items():
            # Find all samples that match any document in this group
            group_sample_matches: dict[str, list[tuple[str, str]]] = defaultdict(list)  # sample_id -> [(doc_id, value)]
            
            for doc_id in group_docs:
                sample_matches = self.find_matching_samples(doc_id)
                for sample_id, values in sample_matches.items():
                    for value in values:
                        group_sample_matches[sample_id].append((doc_id, value))
            
            # Assign all documents in the group to matching samples
            if group_sample_matches:
                # Score each sample match and pick the best
                # Score: (strong_match_count, total_match_count, unique_doc_count)
                scored_samples = [
                    (sample_id, self._compute_match_score(sample_id, matches), matches)
                    for sample_id, matches in group_sample_matches.items()
                ]
                
                # Sort by score descending
                scored_samples.sort(key=lambda x: x[1], reverse=True)
                
                best_sample_id = scored_samples[0][0]
                best_matches = scored_samples[0][2]
                
                for doc_id in group_docs:
                    sample_to_docs[best_sample_id].add(doc_id)
                    matched_docs.add(doc_id)
                
                # Record match details
                for doc_id, value in best_matches:
                    sample_match_details[best_sample_id][doc_id].append(value)
                
                # Track contested documents - samples that also matched but lost
                if len(scored_samples) > 1:
                    for other_sample_id, _, other_matches in scored_samples[1:]:
                        # Record which documents this sample also matched
                        other_doc_values: dict[str, list[str]] = defaultdict(list)
                        for doc_id, value in other_matches:
                            other_doc_values[doc_id].append(value)
                        
                        for doc_id, values in other_doc_values.items():
                            sample_contested[other_sample_id][doc_id] = (
                                best_sample_id,
                                list(set(values))
                            )
        
        # Step 3: Build output
        matched_samples: list[MatchResult] = []
        
        # Include all samples that had any matches (either won or contested)
        all_sample_ids = set(sample_to_docs.keys()) | set(sample_contested.keys())
        
        for sample_id in all_sample_ids:
            sample = self._samples.get(sample_id)
            doc_ids = sample_to_docs.get(sample_id, set())
            
            matched_samples.append(MatchResult(
                sample_id=sample_id,
                sample_name=sample.name if sample else None,
                document_ids=sorted(list(doc_ids)),
                match_details={
                    doc_id: list(set(values))  # Deduplicate values
                    for doc_id, values in sample_match_details[sample_id].items()
                },
                contested_documents=sample_contested.get(sample_id, {}),
            ))
        
        # Sort by sample_id for consistent output
        matched_samples.sort(key=lambda m: m.sample_id)
        
        # Find unmatched documents
        all_doc_ids = set(self._documents.keys())
        unmatched = sorted(list(all_doc_ids - matched_docs))
        
        return MatchingOutput(
            matched_samples=matched_samples,
            unmatched_documents=unmatched,
        )
    
    def get_document(self, doc_id: str) -> Document | None:
        """Get a document by ID."""
        return self._documents.get(doc_id)
    
    def get_sample(self, sample_id: str) -> Sample | None:
        """Get a sample by ID."""
        return self._samples.get(sample_id)
    
    def get_all_documents(self) -> list[Document]:
        """Get all documents."""
        return list(self._documents.values())
    
    def get_all_samples(self) -> list[Sample]:
        """Get all samples."""
        return list(self._samples.values())
    
    def get_stats(self) -> dict[str, Any]:
        """Get engine statistics."""
        return {
            "document_count": len(self._documents),
            "sample_count": len(self._samples),
            "indexed_values": len(self._value_index),
            "indexed_sample_values": len(self._sample_value_index),
        }

