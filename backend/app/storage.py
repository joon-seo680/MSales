"""첨부 파일 저장소: 로컬 폴더(지금 운영) 또는 S3 (AWS).

config.FILES_DIR 이 로컬이면 pathlib.Path, S3 이면 S3Path 다. S3Path 는 이 프로그램이 첨부 파일에 쓰는
Path 기능(/ 로 잇기, exists·read_bytes·write_bytes·unlink·parent.mkdir·resolve·parents)을 똑같이 흉내 내므로
각 화면 코드는 저장소 종류를 몰라도 된다. 파일을 내려보낼 때만 file_response() 를 쓴다.
"""
import posixpath
from pathlib import Path

_client = None


def _s3():
    global _client
    if _client is None:
        import boto3  # S3 를 쓸 때만 필요 (pip install boto3)
        _client = boto3.client("s3")
    return _client


class S3Path:
    def __init__(self, bucket: str, key: str = ""):
        self.bucket = bucket
        self.key = key.strip("/")

    # --- 경로 ---
    def __truediv__(self, other) -> "S3Path":
        part = str(other).replace("\\", "/").strip("/")
        return S3Path(self.bucket, f"{self.key}/{part}" if self.key else part)

    def resolve(self) -> "S3Path":
        k = posixpath.normpath("/" + self.key).lstrip("/") if self.key else ""
        return S3Path(self.bucket, "" if k == "." else k)

    @property
    def parent(self) -> "S3Path":
        return S3Path(self.bucket, posixpath.dirname(self.key))

    @property
    def parents(self) -> list["S3Path"]:
        out, p = [], self
        while p.key:
            p = p.parent
            out.append(p)
        return out

    @property
    def name(self) -> str:
        return posixpath.basename(self.key)

    @property
    def suffix(self) -> str:
        return posixpath.splitext(self.key)[1]

    def __eq__(self, other) -> bool:
        return isinstance(other, S3Path) and (self.bucket, self.key) == (other.bucket, other.key)

    def __hash__(self) -> int:
        return hash((self.bucket, self.key))

    def __str__(self) -> str:
        return f"s3://{self.bucket}/{self.key}"

    __repr__ = __str__

    # --- 파일 ---
    def exists(self) -> bool:
        from botocore.exceptions import ClientError
        try:
            _s3().head_object(Bucket=self.bucket, Key=self.key)
            return True
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    is_file = exists

    def read_bytes(self) -> bytes:
        return _s3().get_object(Bucket=self.bucket, Key=self.key)["Body"].read()

    def write_bytes(self, data: bytes) -> int:
        _s3().put_object(Bucket=self.bucket, Key=self.key, Body=data)
        return len(data)

    def unlink(self, missing_ok: bool = False) -> None:
        if not missing_ok and not self.exists():
            raise FileNotFoundError(str(self))
        _s3().delete_object(Bucket=self.bucket, Key=self.key)

    def mkdir(self, *_, **__) -> None:
        """S3 에는 폴더가 없으므로 할 일 없음."""

    def stat(self):
        from types import SimpleNamespace
        h = _s3().head_object(Bucket=self.bucket, Key=self.key)
        return SimpleNamespace(st_size=h["ContentLength"], st_mtime=h["LastModified"].timestamp())


def root(backend: str, local_dir: str, bucket: str, prefix: str):
    if backend == "s3":
        if not bucket:
            raise RuntimeError("FILES_BACKEND=s3 이면 S3_BUCKET 을 지정해야 합니다.")
        return S3Path(bucket, prefix)
    return Path(local_dir)


def file_response(p, media_type: str | None = None, headers: dict | None = None):
    """첨부 파일 내려보내기 (로컬: 파일 그대로, S3: 읽어서 보냄)."""
    if isinstance(p, S3Path):
        from fastapi.responses import Response
        return Response(p.read_bytes(), media_type=media_type, headers=headers)
    from fastapi.responses import FileResponse
    return FileResponse(p, media_type=media_type, headers=headers)
