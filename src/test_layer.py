import xml.etree.ElementTree as ET  # nosec B405  # parses our own files only
from src.config import ROOT

# Reason: a malformed manifest or overlay only fails the nightly build, hours later
XML_FILES = sorted(
    p for p in ROOT.rglob("*.xml") if not {".venv", ".git"} & set(p.parts)
)


def test_layer_has_xml() -> None:
    """The glob finds the layer's XML, so the parse test can't pass on nothing."""
    # Arrange, Act
    names = {p.name for p in XML_FILES}

    # Assert
    assert {"otium.xml", "microg.xml", "fonts_customization.xml"} <= names


def test_every_xml_parses() -> None:
    """Every manifest, overlay and config XML in the repo is well-formed."""
    # Arrange, Act
    broken = []
    for path in XML_FILES:
        try:
            ET.parse(path)  # noqa: S314  # nosec B314  # our own files
        except ET.ParseError as e:
            broken.append(f"{path}: {e}")

    # Assert
    assert broken == []
