"""Local-only result page. All evidence remains accessible without JavaScript."""
CSS = """
*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#182942;font:15px/1.6 "Malgun Gothic",system-ui,sans-serif}
main{max-width:1056px;margin:auto;padding:30px 28px 52px;overflow-wrap:anywhere}
header,.line,summary{display:flex;align-items:center;gap:14px}header{font:14px/1.6 system-ui,sans-serif;margin:0 0 22px}
strong{letter-spacing:2px}time,summary span,.line select{margin-left:auto}
section,.tiles div{background:white;border:1px solid #dce3eb;border-radius:18px;padding:24px 28px;margin:18px 0 0}
.hero{color:#d5e1f0;background:linear-gradient(115deg,#102238,#17395a);padding:30px 34px;border:none}
.kicker{letter-spacing:1px;font-weight:bold}.hero p{margin:6px 0}.build,code{font:14px/1.7 Consolas,monospace}
.hero .notice{color:#ffde99}.hero .signal{color:white;border-left:3px solid #88bce7;padding:2px 12px;margin:14px 0;font-size:16px;font-weight:600}
.mismatch{background:#ffe7e3;color:#97271d;font-weight:700}
h1,h2,h3{margin:0;letter-spacing:-.045em}h1{font-size:36px;margin:7px 0}h2{font-size:21px}h3{margin-top:22px}
.PASS{color:#83f1ce}.HOLD{color:#ffac9f}.INCOMPLETE{color:#ffe198}
.tiles{display:grid;gap:14px;grid-template-columns:repeat(4,1fr)}.tiles div{padding:17px 22px}
.tiles b{display:block;font:600 26px/1.5 system-ui,sans-serif;color:#162e52}
.note,p,small,time,.muted,summary span,footer,.tiles span{font-size:14px;color:#52667e}
.hero p{color:inherit}p{margin:12px 0}footer{text-align:center;margin:26px auto}
select{background:#f3f6fa;border:1px solid #c1d1db;border-radius:8px;color:inherit;padding:8px 12px;font:inherit}
details{border-top:1px solid #e0e7f0}summary{cursor:pointer;min-height:53px;padding:12px 0}
summary:before{content:"+";color:#506689;font:20px monospace}details[open]>summary:before{content:"−"}
summary b{display:inline-block;min-width:112px}.bad b{color:#ae3328}.warn b{color:#89500a}.good b{color:#006d51}
summary:hover{background:#f6f8ff}.body{padding:6px 16px 18px;background:#f8fbff;border-radius:9px;margin-bottom:14px}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;text-align:left;margin:14px 0;font-size:14px}
th{background:#eaf0f6}th,td{padding:9px 12px;border-bottom:1px solid #dce3eb}td{vertical-align:top}.scroll td{min-width:100px}
@media(max-width:650px){main{padding:18px 12px}header{flex-wrap:wrap;gap:6px 12px;margin:0}time{width:100%;font-size:12px}
.tiles{grid-template-columns:1fr 1fr;gap:10px;margin-top:12px}.tiles div{padding:12px;margin:0}
.hero,section{padding:18px 16px}.tiles b,h1{font-size:24px}.tiles span{font-size:13px}
summary,.line{flex-wrap:wrap;gap:6px 10px}summary span{width:100%;padding-left:21px}
h2{font-size:18px}.line select{padding:6px 8px;font-size:13px}th,td{padding:6px}.body{padding:10px}
.observed{table-layout:fixed;font-size:13px}.observed th:first-child{width:30%}
.observed th:nth-child(2){width:17%}.scroll .observed td{min-width:0}.hero .signal{font-size:14px}
.observed th,.observed td{padding:6px 4px}}
@media print{.line select{display:none}.card{break-inside:avoid}section{border:none}body{background:white}}
"""
FILTER = """
document.querySelector('select').addEventListener('change', function() {
  document.querySelectorAll('[data-state]').forEach(card => {
    card.hidden = !!this.value && card.dataset.state !== this.value;
  });
});
"""
