"""A browser upload supplies bytes, never paths on the API host."""
from dataclasses import asdict

from pydantic import BaseModel, Field

from kairos.config import Settings
from kairos.data.protocol import WarehouseProtocol
from kairos.ingest.base import SourceRef
from kairos.ingest.pipeline import ingest
from kairos.ingest.report import quality_report


class CsvFile(BaseModel):
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\.csv$")
    text: str = Field(min_length=1)


class CsvUpload(BaseModel):
    files: list[CsvFile] = Field(min_length=1, max_length=12)


class BrowserCsv:
    name = "browser_csv"

    def __init__(self, files: list[CsvFile]) -> None:
        self.files = {file.name: file.text.encode("utf-8") for file in files}
        if len(self.files) != len(files):
            from kairos.ingest.base import IngestError

            raise IngestError("File names must be unique.")

    def list_files(self) -> list[SourceRef]:
        return [SourceRef(name, len(data)) for name, data in self.files.items()]

    def read(self, ref: SourceRef) -> bytes:
        return self.files[ref.name]


def load_upload(wh: WarehouseProtocol, upload: CsvUpload, settings: Settings) -> dict[str, object]:
    files = ingest(wh, BrowserCsv(upload.files), max_file_bytes=settings.ingest_max_file_bytes)
    return {"files": [asdict(file) for file in files], "quality": quality_report(wh, settings)}
