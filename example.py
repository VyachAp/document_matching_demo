#!/usr/bin/env python3
"""
Example script demonstrating the document matching system.

This shows how documents are matched to samples based on field values,
including transitive matching where documents match each other and 
indirectly match samples.
"""

from document_matcher import (
    MatchingEngine,
    MatchingState,
    Document,
    Sample,
    SampleDescription,
)
from document_matcher.engine import MatchingConfig


def main() -> None:
    """Run the example matching scenario."""
    
    # Create the matching state manager
    state = MatchingState()
    
    # Configure matching behavior
    config = MatchingConfig(
        # Values too common to be useful for matching
        excluded_values={"n/a", "na", "none", "null", "unknown", "-", "", "true", "false"},
        # Minimum value length to consider
        min_value_length=2,
        # Fields that are strong identifiers
        strong_match_fields={
            "invoice_number", "po_number", "order_number", "reference_number",
            "transaction_id", "tracking_number", "key1", "key2", "key3"
        },
        # Fields that might match across unrelated transactions
        weak_match_fields={"company_name", "date", "currency"},
        # Require strong field matches to link documents together
        require_strong_match_for_document_linking=False,  # For this example, allow any match
    )
    state.set_config(config)
    
    # =========================================================================
    # Define Samples (from the example in requirements)
    # =========================================================================
    
    samples = [
        Sample(
            id="sample_1",
            name="Sample 1",
            description=SampleDescription(fields={
                "invoice_number": "poiu",
                "payment_amount": "$111",
                "company_name": "Alice's Apples",
                "date": "1-11-2023",
            })
        ),
        Sample(
            id="sample_2",
            name="Sample 2",
            description=SampleDescription(fields={
                "invoice_number": "abc",
                "payment_amount": "$321",
                "company_name": "Bob's Banana",
                "date": "1-11-2023",
            })
        ),
        Sample(
            id="sample_3",
            name="Sample 3",
            description=SampleDescription(fields={
                "invoice_number": "xkcd",
                "payment_amount": "$553",
                "company_name": "Charlie's Cherris",
                "date": "1-14-2023",
            })
        ),
    ]
    
    for sample in samples:
        state.add_sample(sample)
    
    print("=" * 60)
    print("SAMPLES DEFINED:")
    print("=" * 60)
    for sample in samples:
        print(f"\n{sample.name} ({sample.id}):")
        for key, value in sample.description.fields.items():
            print(f"  {key}: {value}")
    
    # =========================================================================
    # Add Documents (from the example in requirements)
    # =========================================================================
    
    # Doc1 directly matches Sample 2 via "abc" (key2 matches invoice_number)
    doc1 = Document(
        id="doc1",
        fields={
            "key1": "1234",
            "key2": "abc",  # This matches Sample 2's invoice_number
            "key3": "qwer",
        },
        source="Invoice"
    )
    
    # Doc2 matches Doc1 via "1234" (key2 matches Doc1's key1)
    # Through transitive matching, Doc2 should also be in Sample 2
    doc2 = Document(
        id="doc2",
        fields={
            "key1": "asdf",
            "key2": "1234",  # This matches Doc1's key1
            "key3": "xyz",
        },
        source="Purchase Order"
    )
    
    # Doc3 directly matches Sample 1 via "poiu"
    doc3 = Document(
        id="doc3",
        fields={
            "reference": "poiu",  # Matches Sample 1's invoice_number
            "amount": "$111",     # Also matches Sample 1's payment_amount
            "vendor": "Alice's Apples",  # Also matches Sample 1's company_name
        },
        source="Payment Receipt"
    )
    
    # Doc4 matches Sample 3 directly
    doc4 = Document(
        id="doc4",
        fields={
            "invoice_num": "xkcd",
            "total": "$553",
        },
        source="Invoice"
    )
    
    # Doc5 matches Doc4 via shared data (and thus Sample 3)
    doc5 = Document(
        id="doc5",
        fields={
            "po_reference": "XKCD-2024",  # Note: different case, but "xkcd" is a substring
            "confirmation": "xkcd",  # Exact match to Doc4's invoice_num
        },
        source="Confirmation"
    )
    
    # Doc6 doesn't match any sample
    doc6 = Document(
        id="doc6",
        fields={
            "order_id": "9999",
            "random_field": "unrelated_value",
        },
        source="Unknown Document"
    )
    
    documents = [doc1, doc2, doc3, doc4, doc5, doc6]
    state.add_documents(documents)
    
    print("\n" + "=" * 60)
    print("DOCUMENTS ADDED:")
    print("=" * 60)
    for doc in documents:
        print(f"\n{doc.id} (source: {doc.source}):")
        for key, value in doc.fields.items():
            print(f"  {key}: {value}")
    
    # =========================================================================
    # Compute and Display Matches
    # =========================================================================
    
    print("\n" + "=" * 60)
    print("COMPUTING MATCHES...")
    print("=" * 60)
    
    output = state.compute_matches()
    
    print("\n" + "=" * 60)
    print("MATCHING RESULTS:")
    print("=" * 60)
    
    for match in output.matched_samples:
        print(f"\n{match.sample_name or match.sample_id}:")
        print(f"  Documents: {', '.join(match.document_ids)}")
        print("  Match details:")
        for doc_id, values in match.match_details.items():
            print(f"    {doc_id}: matched on values {values}")
    
    if output.unmatched_documents:
        print(f"\nUnmatched documents: {', '.join(output.unmatched_documents)}")
    else:
        print("\nAll documents matched!")
    
    # =========================================================================
    # Export Results to JSON
    # =========================================================================
    
    print("\n" + "=" * 60)
    print("JSON OUTPUT:")
    print("=" * 60)
    print(output.to_json(indent=2))
    
    # Save results to file
    state.export_results("output/matching_results.json")
    print("\nResults exported to: output/matching_results.json")
    
    # =========================================================================
    # Demonstrate Dynamic Updates
    # =========================================================================
    
    print("\n" + "=" * 60)
    print("DYNAMIC UPDATE: Adding new document...")
    print("=" * 60)
    
    # Add a new document that matches Sample 1
    doc7 = Document(
        id="doc7",
        fields={
            "related_invoice": "poiu",  # Matches Sample 1
            "notes": "Follow-up for Alice's Apples order",
        },
        source="Follow-up Note"
    )
    state.add_document(doc7)
    
    # Recompute matches
    output = state.compute_matches()
    
    print(f"\nAfter adding doc7 (matches 'poiu'):")
    for match in output.matched_samples:
        if match.sample_id == "sample_1":
            print(f"  Sample 1 now contains: {', '.join(match.document_ids)}")
    
    # =========================================================================
    # Save State for Later
    # =========================================================================
    
    state.save("output/matching_state.json")
    print("\nState saved to: output/matching_state.json")
    
    # =========================================================================
    # Statistics
    # =========================================================================
    
    print("\n" + "=" * 60)
    print("STATISTICS:")
    print("=" * 60)
    stats = state.get_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()

