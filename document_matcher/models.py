"""Data models for the document matching system."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Document:
    """Represents a document with extracted JSON fields."""
    
    id: str
    fields: dict[str, Any]
    created_at: datetime = field(default_factory=datetime.now)
    source: str | None = None
    
    def get_all_values(self) -> set[str]:
        """Extract all string values from the document fields (flattened)."""
        values: set[str] = set()
        self._extract_values(self.fields, values)
        return values
    
    def _extract_values(self, obj: Any, values: set[str]) -> None:
        """Recursively extract all values from nested structures."""
        if isinstance(obj, dict):
            for v in obj.values():
                self._extract_values(v, values)
        elif isinstance(obj, list):
            for item in obj:
                self._extract_values(item, values)
        elif obj is not None:
            # Normalize value to string for comparison
            str_val = str(obj).strip()
            if str_val:
                values.add(str_val)
    
    def to_dict(self) -> dict[str, Any]:
        """Serialize document to dictionary."""
        return {
            "id": self.id,
            "fields": self.fields,
            "created_at": self.created_at.isoformat(),
            "source": self.source,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Document:
        """Deserialize document from dictionary."""
        created_at = datetime.now()
        if "created_at" in data:
            created_at = datetime.fromisoformat(data["created_at"])
        
        return cls(
            id=data["id"],
            fields=data["fields"],
            created_at=created_at,
            source=data.get("source"),
        )
    
    def __hash__(self) -> int:
        return hash(self.id)
    
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Document):
            return False
        return self.id == other.id


@dataclass
class SampleDescription:
    """Description fields that identify a sample."""
    
    fields: dict[str, Any]
    
    def get_all_values(self) -> set[str]:
        """Extract all string values from description fields."""
        values: set[str] = set()
        for v in self.fields.values():
            if v is not None:
                str_val = str(v).strip()
                if str_val:
                    values.add(str_val)
        return values
    
    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {"fields": self.fields}
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SampleDescription:
        """Deserialize from dictionary."""
        return cls(fields=data["fields"])


@dataclass
class Sample:
    """Represents a sample - a group of related documents for a transaction."""
    
    id: str
    description: SampleDescription
    name: str | None = None
    
    def get_identifying_values(self) -> set[str]:
        """Get values that can be used to match documents to this sample."""
        return self.description.get_all_values()
    
    def to_dict(self) -> dict[str, Any]:
        """Serialize sample to dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description.to_dict(),
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Sample:
        """Deserialize sample from dictionary."""
        return cls(
            id=data["id"],
            name=data.get("name"),
            description=SampleDescription.from_dict(data["description"]),
        )
    
    def __hash__(self) -> int:
        return hash(self.id)
    
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Sample):
            return False
        return self.id == other.id


@dataclass
class MatchResult:
    """Result of matching documents to samples."""
    
    sample_id: str
    sample_name: str | None
    document_ids: list[str]
    match_details: dict[str, list[str]]  # doc_id -> list of matching values
    # Documents that matched this sample but were assigned elsewhere due to ambiguity
    # Maps doc_id -> (assigned_sample_id, matching_values)
    contested_documents: dict[str, tuple[str, list[str]]] = field(default_factory=dict)
    
    def to_dict(self) -> dict[str, Any]:
        """Serialize match result to dictionary."""
        result = {
            "sample_id": self.sample_id,
            "sample_name": self.sample_name,
            "document_ids": self.document_ids,
            "match_details": self.match_details,
        }
        if self.contested_documents:
            result["contested_documents"] = {
                doc_id: {"assigned_to": assigned_to, "matching_values": values}
                for doc_id, (assigned_to, values) in self.contested_documents.items()
            }
        return result
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MatchResult:
        """Deserialize match result from dictionary."""
        contested = {}
        if "contested_documents" in data:
            for doc_id, info in data["contested_documents"].items():
                contested[doc_id] = (info["assigned_to"], info["matching_values"])
        return cls(
            sample_id=data["sample_id"],
            sample_name=data.get("sample_name"),
            document_ids=data["document_ids"],
            match_details=data.get("match_details", {}),
            contested_documents=contested,
        )


@dataclass
class UnmatchedDocuments:
    """Documents that didn't match any sample."""
    
    document_ids: list[str]
    
    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {"document_ids": self.document_ids}


@dataclass
class MatchingOutput:
    """Complete output of the matching process."""
    
    matched_samples: list[MatchResult]
    unmatched_documents: list[str]
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "matched_samples": [m.to_dict() for m in self.matched_samples],
            "unmatched_documents": self.unmatched_documents,
            "timestamp": self.timestamp.isoformat(),
        }
    
    def to_json(self, indent: int = 2) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict(), indent=indent)
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MatchingOutput:
        """Deserialize from dictionary."""
        return cls(
            matched_samples=[MatchResult.from_dict(m) for m in data["matched_samples"]],
            unmatched_documents=data["unmatched_documents"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
        )

