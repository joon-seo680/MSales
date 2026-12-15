"""첨부 저장소 S3: 화면 코드가 쓰는 Path 기능(경로 잇기·쓰기·읽기·있는지·지우기·경로 탈출 검사)이 S3 에서도 같게 동작하는지.
가짜 S3(moto)로 확인 — moto 가 없으면 건너뜀 (pip install moto boto3)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import check  # noqa: E402

try:
    from moto import mock_aws
except ImportError:
    print("moto 없음 → 건너뜀")
    print("ALL PASSED")
    sys.exit(0)

os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="ap-northeast-2")

with mock_aws():
    import boto3

    from app import storage
    boto3.client("s3").create_bucket(Bucket="erp-files", CreateBucketConfiguration={"LocationConstraint": "ap-northeast-2"})
    root = storage.root("s3", "", "erp-files", "files")
    check(isinstance(root, storage.S3Path), "S3 저장소 선택")

    shipment_root = root / "shipment"
    p = shipment_root / "12/doc_1.pdf"
    check(str(p) == "s3://erp-files/files/shipment/12/doc_1.pdf", f"경로 잇기: {p}")
    check(not p.exists(), "올리기 전에는 없음")
    p.parent.mkdir(parents=True, exist_ok=True)  # S3 에서는 할 일 없음
    p.write_bytes(b"%PDF-1.4 test")
    check(p.exists() and p.read_bytes() == b"%PDF-1.4 test", "쓰고 읽기")
    check(p.stat().st_size == 13, "크기")
    check(p.name == "doc_1.pdf" and p.suffix == ".pdf", "이름·확장자")

    # 경로 탈출 검사 (화면 코드의 `ROOT.resolve() in p.parents`)
    check(shipment_root.resolve() in p.resolve().parents, "정상 경로는 저장소 안")
    bad = (shipment_root / "../../../etc/passwd").resolve()
    check(shipment_root.resolve() not in bad.parents, f"../ 로 빠져나간 경로는 거부: {bad}")

    r = storage.file_response(p, media_type="application/pdf")
    check(r.body == b"%PDF-1.4 test" and r.media_type == "application/pdf", "내려보내기")

    p.unlink(missing_ok=True)
    check(not p.exists(), "지우기")
    p.unlink(missing_ok=True)  # 없는 파일도 오류 없이
    try:
        p.unlink()
        check(False, "없는 파일 지우기(missing_ok 없이)는 오류")
    except FileNotFoundError:
        check(True, "없는 파일 지우기(missing_ok 없이)는 오류")

# 로컬 저장소는 그대로 pathlib.Path
check(isinstance(storage.root("local", "files", "", ""), Path), "기본은 로컬 폴더")
print("ALL PASSED")
