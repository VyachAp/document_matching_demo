#!/usr/bin/env python3
"""
Command-line interface for the document matching system.

Usage:
    python cli.py --samples samples.json --documents documents.json --output results.json
    python cli.py --state state.json --add-document new_doc.json --output results.json
"""

import argparse
import json
import sys
from pathlib import Path

from document_matcher import MatchingState, Document, Sample, SampleDescription
from document_matcher.engine import MatchingConfig


def load_config(config_path: str | None) -> MatchingConfig:
    """Load configuration from file or return defaults."""
    if config_path and Path(config_path).exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return MatchingConfig.from_dict(data)
    return MatchingConfig()


def main() -> None:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Match documents to transaction samples based on field values"
    )
    
    parser.add_argument(
        "--samples", "-s",
        help="Path to samples JSON file",
        type=str,
    )
    
    parser.add_argument(
        "--documents", "-d",
        help="Path to documents JSON file",
        type=str,
    )
    
    parser.add_argument(
        "--state",
        help="Path to state file (load existing or save new)",
        type=str,
    )
    
    parser.add_argument(
        "--add-document",
        help="Path to single document JSON to add",
        type=str,
    )
    
    parser.add_argument(
        "--add-sample",
        help="Path to single sample JSON to add",
        type=str,
    )
    
    parser.add_argument(
        "--config", "-c",
        help="Path to configuration JSON file",
        type=str,
    )
    
    parser.add_argument(
        "--output", "-o",
        help="Path to output results JSON file",
        type=str,
        default="matching_results.json",
    )
    
    parser.add_argument(
        "--save-state",
        help="Path to save state after processing",
        type=str,
    )
    
    parser.add_argument(
        "--quiet", "-q",
        help="Suppress output except errors",
        action="store_true",
    )
    
    parser.add_argument(
        "--stats",
        help="Print statistics about the matching",
        action="store_true",
    )
    
    args = parser.parse_args()
    
    # Initialize state
    state = MatchingState()
    
    # Load existing state if provided
    if args.state and Path(args.state).exists():
        if not args.quiet:
            print(f"Loading state from: {args.state}")
        state.load(args.state)
    
    # Apply configuration
    config = load_config(args.config)
    state.set_config(config)
    
    # Import samples
    if args.samples:
        if not Path(args.samples).exists():
            print(f"Error: Samples file not found: {args.samples}", file=sys.stderr)
            sys.exit(1)
        count = state.import_samples_from_json(args.samples)
        if not args.quiet:
            print(f"Imported {count} samples from: {args.samples}")
    
    # Import documents
    if args.documents:
        if not Path(args.documents).exists():
            print(f"Error: Documents file not found: {args.documents}", file=sys.stderr)
            sys.exit(1)
        count = state.import_documents_from_json(args.documents)
        if not args.quiet:
            print(f"Imported {count} documents from: {args.documents}")
    
    # Add single document
    if args.add_document:
        if not Path(args.add_document).exists():
            print(f"Error: Document file not found: {args.add_document}", file=sys.stderr)
            sys.exit(1)
        with open(args.add_document, 'r', encoding='utf-8') as f:
            doc_data = json.load(f)
        
        if "fields" in doc_data:
            doc = Document.from_dict(doc_data)
        else:
            doc_id = doc_data.pop("id", None) or doc_data.pop("_id", "new_doc")
            doc = Document(id=str(doc_id), fields=doc_data)
        
        state.add_document(doc)
        if not args.quiet:
            print(f"Added document: {doc.id}")
    
    # Add single sample
    if args.add_sample:
        if not Path(args.add_sample).exists():
            print(f"Error: Sample file not found: {args.add_sample}", file=sys.stderr)
            sys.exit(1)
        with open(args.add_sample, 'r', encoding='utf-8') as f:
            sample_data = json.load(f)
        
        if "description" in sample_data:
            sample = Sample.from_dict(sample_data)
        else:
            sample_id = sample_data.pop("id", None) or sample_data.pop("sample_number", "new_sample")
            sample_name = sample_data.pop("name", None)
            sample = Sample(
                id=str(sample_id),
                name=sample_name,
                description=SampleDescription(fields=sample_data)
            )
        
        state.add_sample(sample)
        if not args.quiet:
            print(f"Added sample: {sample.id}")
    
    # Compute and export matches
    output = state.export_results(args.output)
    
    if not args.quiet:
        print(f"\nMatching Results:")
        print(f"  Matched samples: {len(output.matched_samples)}")
        for match in output.matched_samples:
            print(f"    {match.sample_name or match.sample_id}: {len(match.document_ids)} documents")
        print(f"  Unmatched documents: {len(output.unmatched_documents)}")
        if output.unmatched_documents:
            print(f"    {', '.join(output.unmatched_documents[:5])}", end="")
            if len(output.unmatched_documents) > 5:
                print(f" ... and {len(output.unmatched_documents) - 5} more")
            else:
                print()
        print(f"\nResults exported to: {args.output}")
    
    # Save state if requested
    if args.save_state:
        state.save(args.save_state)
        if not args.quiet:
            print(f"State saved to: {args.save_state}")
    elif args.state:
        state.save(args.state)
        if not args.quiet:
            print(f"State saved to: {args.state}")
    
    # Print stats
    if args.stats:
        stats = state.get_stats()
        print("\nStatistics:")
        for key, value in stats.items():
            print(f"  {key}: {value}")


if __name__ == "__main__":
    main()

