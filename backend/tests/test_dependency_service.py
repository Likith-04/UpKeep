import pytest

from app.services.dependency_service import (
    InvalidDependencyInputError,
    normalize_package_name,
    normalize_version,
)


@pytest.mark.parametrize(
    ("raw", "expected_norm"),
    [
        ("My_Package", "my-package"),
        ("my-package", "my-package"),
        ("my.package", "my-package"),
        ("MY-PACKAGE", "my-package"),
        ("Pillow", "pillow"),
        ("  scikit_learn  ", "scikit-learn"),
        ("a", "a"),
    ],
)
def test_normalize_package_name_valid_and_equivalent(raw: str, expected_norm: str) -> None:
    original, normalized = normalize_package_name(raw)
    assert original == raw.strip()
    assert normalized == expected_norm


@pytest.mark.parametrize(
    "raw",
    ["", "   ", "-leading", "trailing-", "has space", "../evil", "pkg/sub", "pkg@1.0"],
)
def test_normalize_package_name_rejects_invalid(raw: str) -> None:
    with pytest.raises(InvalidDependencyInputError):
        normalize_package_name(raw)


@pytest.mark.parametrize(
    ("raw", "expected_canonical"),
    [
        ("1.0", "1"),
        ("1.0.0", "1"),
        ("1.0.0.0", "1"),
        ("v1.0.0", "1"),
        ("9.0.0", "9"),
        ("01.02.03", "1.2.3"),
        ("2.0-rc1", "2rc1"),
        ("2.0rc1", "2rc1"),
    ],
)
def test_normalize_version_valid_and_equivalent(raw: str, expected_canonical: str) -> None:
    original, canonical = normalize_version(raw)
    assert original == raw.strip()
    assert canonical == expected_canonical


@pytest.mark.parametrize("raw", ["", "   ", "not-a-version", "1.2.3.x", ">=1.0.0"])
def test_normalize_version_rejects_invalid(raw: str) -> None:
    with pytest.raises(InvalidDependencyInputError):
        normalize_version(raw)
