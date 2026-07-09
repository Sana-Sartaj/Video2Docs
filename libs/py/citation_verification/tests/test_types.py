from citation_verification import VerificationRequest, VerificationResult


def test_request_is_immutable_value_object() -> None:
    request = VerificationRequest(claim="X is Y", cited_chunk_ids=[1, 2])
    assert request == VerificationRequest(claim="X is Y", cited_chunk_ids=[1, 2])


def test_result_defaults_to_no_reason() -> None:
    result = VerificationResult(grounded=True)
    assert result.reason is None
