"""PaddleOCR (paddlepaddle CPU) smoke test on one real still: install/run reproducibility and CPU time only.
Run in a separate scratch venv (paddlepaddle + paddleocr), never in code/.venv. Usage: paddle_smoke.py IMAGE"""
import os, sys, time

os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
t0 = time.perf_counter()
from paddleocr import PaddleOCR  # noqa: E402

ocr = PaddleOCR(lang="en", use_doc_orientation_classify=False, use_doc_unwarping=False,
                use_textline_orientation=False, device="cpu",
                # paddlepaddle 3.3.1 on Windows: predict fails with oneDNN on (NotImplementedError
                # ConvertPirAttribute2RuntimeAttribute); PADDLE_SMOKE_MKLDNN=1 reproduces it.
                enable_mkldnn=os.environ.get("PADDLE_SMOKE_MKLDNN") == "1")
print("import+init s", round(time.perf_counter() - t0, 1), flush=True)
for i in range(3):
    t = time.perf_counter()
    res = ocr.predict(sys.argv[1])
    texts = [x for r in res for x in r["rec_texts"]]
    print("predict s", round(time.perf_counter() - t, 2), texts[:8], flush=True)
