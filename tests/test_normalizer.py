from backend.app.engine.normalizer.normalizer import Normalizer


def test_normalizer_cleans_text_to_canonical_form() -> None:
    assert Normalizer.clean_text("Cash Sale Control - I & M a/c-Receipt") == (
        "CASH SALE CONTROL I M A C RECEIPT"
    )


def test_normalizer_cleans_reference_to_alphanumeric_key() -> None:
    assert Normalizer.clean_reference("  ref-001/abc ") == "REF001ABC"
