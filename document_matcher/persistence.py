"""Persistence layer for saving and loading matching state."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import Document, Sample, SampleDescription, MatchingOutput
from .engine import MatchingEngine, MatchingConfig


class MatchingState:
    """Manages persistence of the matching engine state.
    
    Supports:
    - Saving/loading complete state (documents, samples, config)
    - Incremental updates (add/remove documents and samples)
    - Export of matching results
    """
    
    def __init__(self, state_file: str | Path | None = None) -> None:
        self._state_file = Path(state_file) if state_file else None
        self._engine: MatchingEngine | None = None
        self._last_saved: datetime | None = None
    
    @property
    def engine(self) -> MatchingEngine:
        """Get or create the matching engine."""
        if self._engine is None:
            self._engine = MatchingEngine()
        return self._engine
    
    def set_config(self, config: MatchingConfig) -> None:
        """Set the matching configuration."""
        if self._engine is None:
            self._engine = MatchingEngine(config)
        else:
            self._engine.config = config
    
    def add_document(self, document: Document) -> None:
        """Add a document and optionally auto-save."""
        self.engine.add_document(document)
    
    def add_documents(self, documents: list[Document]) -> None:
        """Add multiple documents."""
        for doc in documents:
            self.engine.add_document(doc)
    
    def add_sample(self, sample: Sample) -> None:
        """Add a sample."""
        self.engine.add_sample(sample)
    
    def add_samples(self, samples: list[Sample]) -> None:
        """Add multiple samples."""
        for sample in samples:
            self.engine.add_sample(sample)
    
    def remove_document(self, doc_id: str) -> bool:
        """Remove a document."""
        return self.engine.remove_document(doc_id)
    
    def remove_sample(self, sample_id: str) -> bool:
        """Remove a sample."""
        return self.engine.remove_sample(sample_id)
    
    def compute_matches(self) -> MatchingOutput:
        """Compute and return matches."""
        return self.engine.compute_matches()
    
    def save(self, file_path: str | Path | None = None) -> None:
        """Save the current state to a JSON file."""
        save_path = Path(file_path) if file_path else self._state_file
        if save_path is None:
            raise ValueError("No state file specified")
        
        state = {
            "version": "1.0",
            "saved_at": datetime.now().isoformat(),
            "config": self.engine.config.to_dict(),
            "documents": [doc.to_dict() for doc in self.engine.get_all_documents()],
            "samples": [sample.to_dict() for sample in self.engine.get_all_samples()],
        }
        
        save_path.parent.mkdir(parents=True, exist_ok=True)
        with open(save_path, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
        
        self._state_file = save_path
        self._last_saved = datetime.now()
    
    def load(self, file_path: str | Path | None = None) -> None:
        """Load state from a JSON file."""
        load_path = Path(file_path) if file_path else self._state_file
        if load_path is None:
            raise ValueError("No state file specified")
        
        if not load_path.exists():
            raise FileNotFoundError(f"State file not found: {load_path}")
        
        with open(load_path, 'r', encoding='utf-8') as f:
            state = json.load(f)
        
        # Load config
        config = MatchingConfig.from_dict(state.get("config", {}))
        self._engine = MatchingEngine(config)
        
        # Load documents
        for doc_data in state.get("documents", []):
            doc = Document.from_dict(doc_data)
            self._engine.add_document(doc)
        
        # Load samples
        for sample_data in state.get("samples", []):
            sample = Sample.from_dict(sample_data)
            self._engine.add_sample(sample)
        
        self._state_file = load_path
    
    def export_results(self, file_path: str | Path) -> MatchingOutput:
        """Compute matches and export results to a JSON file."""
        output = self.compute_matches()
        
        export_path = Path(file_path)
        export_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(export_path, 'w', encoding='utf-8') as f:
            f.write(output.to_json(indent=2))
        
        return output
    
    def import_documents_from_json(self, file_path: str | Path) -> int:
        """Import documents from a JSON file.
        
        Expected format:
        {
            "documents": [
                {"id": "doc1", "fields": {...}},
                ...
            ]
        }
        
        Or just a list:
        [
            {"id": "doc1", "fields": {...}},
            ...
        ]
        
        Returns: number of documents imported
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if isinstance(data, list):
            docs_data = data
        elif isinstance(data, dict) and "documents" in data:
            docs_data = data["documents"]
        else:
            raise ValueError("Invalid document import format")
        
        count = 0
        for doc_data in docs_data:
            # Support both {"id": "x", "fields": {...}} and {"id": "x", ...}
            if "fields" in doc_data:
                doc = Document.from_dict(doc_data)
            else:
                doc_id = doc_data.pop("id", None) or doc_data.pop("_id", None)
                if doc_id is None:
                    doc_id = f"doc_{count}"
                doc = Document(id=str(doc_id), fields=doc_data)
            
            self.engine.add_document(doc)
            count += 1
        
        return count
    
    def import_samples_from_json(self, file_path: str | Path) -> int:
        """Import samples from a JSON file.
        
        Expected format:
        {
            "samples": [
                {"id": "sample1", "name": "Sample 1", "description": {"fields": {...}}},
                ...
            ]
        }
        
        Or a simpler format (list of dicts where each dict has an id/name and other fields):
        [
            {"sample_number": "1", "invoice_number": "abc", ...},
            ...
        ]
        
        Returns: number of samples imported
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if isinstance(data, list):
            samples_data = data
        elif isinstance(data, dict) and "samples" in data:
            samples_data = data["samples"]
        else:
            raise ValueError("Invalid sample import format")
        
        count = 0
        for sample_data in samples_data:
            # Support full format
            if "description" in sample_data and isinstance(sample_data["description"], dict):
                sample = Sample.from_dict(sample_data)
            else:
                # Simple format: all fields except id/name are description fields
                sample_id = sample_data.pop("id", None) or sample_data.pop("sample_number", None)
                if sample_id is None:
                    sample_id = f"sample_{count + 1}"
                
                sample_name = sample_data.pop("name", None) or sample_data.pop("sample_name", None)
                
                sample = Sample(
                    id=str(sample_id),
                    name=sample_name,
                    description=SampleDescription(fields=sample_data)
                )
            
            self.engine.add_sample(sample)
            count += 1
        
        return count
    
    def get_stats(self) -> dict[str, Any]:
        """Get current state statistics."""
        stats = self.engine.get_stats()
        stats["state_file"] = str(self._state_file) if self._state_file else None
        stats["last_saved"] = self._last_saved.isoformat() if self._last_saved else None
        return stats


def create_document(doc_id: str, fields: dict[str, Any], source: str | None = None) -> Document:
    """Helper function to create a document."""
    return Document(id=doc_id, fields=fields, source=source)


def create_sample(
    sample_id: str, 
    description_fields: dict[str, Any],
    name: str | None = None
) -> Sample:
    """Helper function to create a sample."""
    return Sample(
        id=sample_id,
        name=name,
        description=SampleDescription(fields=description_fields)
    )

