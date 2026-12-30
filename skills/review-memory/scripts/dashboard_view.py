"""Static header for the offline report."""

HEADER = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Harness² · Обучение</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#192842;font:15px/1.5 system-ui}
main{max-width:1160px;margin:auto;padding:5vw 4vw}h1{font-size:clamp(26px,4vw,42px);letter-spacing:-.04em;margin:0 0 28px}
h2{font-size:21px;margin:36px 0 14px}section{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
article,details{background:white;border:1px solid #dfe6ef;border-radius:14px;padding:20px}
article:first-child{background:#173e41;color:white}article:first-child small{color:#b8ded3}
strong{display:block;font-size:29px;margin:12px 0;font-weight:650;letter-spacing:-.03em}
small,p,footer{font-size:13px;color:#51637d;font-weight:400}details{margin-bottom:10px}
summary{cursor:pointer;font-weight:650;overflow-wrap:anywhere}summary small{float:right}
div{overflow:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td,th{text-align:right;white-space:nowrap;padding:12px;border-top:1px solid #e1e6ec}
td:first-child,th:first-child{text-align:left}th{font-size:12px;color:#52647c}footer{margin:28px 0;max-width:760px}
@media(max-width:900px){section{grid-template-columns:1fr 1fr}summary small{display:block;float:none;margin-top:6px}}
@media(max-width:510px){section{grid-template-columns:1fr}article,details{padding:14px}strong{margin:3px 0}}
</style></head><body><main><h1>Harness² · Обучение</h1><section>
"""
