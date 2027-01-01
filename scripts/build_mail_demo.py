"""A small SYNTHETIC mailbox for development and for the local website (ADR-076).

    python3 scripts/build_mail_demo.py data/processed/spec-web/samples data/synthetic/mail-demo

Suppliers, orders and materials are those of the simulated ERP on 2027-01-14; the attachments are
the SYNTHETIC samples of SpecGuard. All addresses end in ".example" and cannot receive mail.
The mails that test the program are written by somebody else and are not in this file.
"""

# ruff: noqa: RUF001
import json
import sys
from email.message import EmailMessage
from pathlib import Path

samples, out = Path(sys.argv[1]), Path(sys.argv[2])
SUPPLIERS = {
    "S-001": ("宏泰鋁業 陳業務", "sales@hongtai.example"),
    "S-002": ("晶研材料 業務", "sales@jingyan.example"),
    "S-003": ("永順電子 業務", "sales@yongshun.example"),
    "S-004": ("東和玻璃 業務", "sales@donghe.example"),
    "S-005": ("Sunrise Polymer Sales", "sales@sunrise.example"),
    "S-006": ("立群五金 業務", "sales@liqun.example"),
    "S-007": ("佳信包材 業務", "sales@jiaxin.example"),
    "S-008": ("Nordlink Cable Sales", "sales@nordlink.example"),
    "S-009": ("台新化工 業務", "sales@taixin.example"),
    "S-010": ("大成膠業 業務", "sales@dacheng.example"),
    "S-011": ("合豐金屬 業務", "sales@hefeng.example"),
    "S-012": ("瑞昇電材 業務", "sales@ruisheng.example"),
    "S-013": ("Pacific Film Sales", "sales@pacificfilm.example"),
    "S-014": ("聯友五金 業務", "sales@lianyou.example"),
    "S-015": ("正揚印刷 業務", "sales@zhengyang.example"),
}
COLLEAGUES = [
    ("C-01", "王小姐（採購）", "wang@factory.example", "PURCHASING"),
    ("C-02", "張先生（採購）", "zhang@factory.example", "PURCHASING"),
    ("C-03", "林先生（物控）", "lin@factory.example", "MATERIAL_CONTROL"),
    ("C-04", "陳小姐（品保）", "chen@factory.example", "QUALITY"),
    ("C-05", "李經理（採購主管）", "li@factory.example", "MANAGER"),
]
contacts = [
    {"contact_id": i, "name": n, "email": e, "kind": "INTERNAL", "role": r}
    for i, n, e, r in COLLEAGUES
]
contacts += [
    {"contact_id": f"C-{s}", "name": n, "email": e, "kind": "SUPPLIER", "supplier_id": s}
    for s, (n, e) in SUPPLIERS.items()
]

# (file name, sender, subject, text, attached sample and the name it gets, hour)
MAILS = [
    (
        "dev-01",
        "S-001",
        "鋁框長邊 品質規格 AFP-31135",
        "王小姐您好，\n\n附上鋁框長邊 RM-1001 的品質規格，型號 AFP-31135，請查收。\n\n宏泰鋁業 陳",
        ("frame-quality-spec.pdf", "AFP-31135_品質規格.pdf"),
        "08:05",
    ),
    (
        "dev-02",
        "S-012",
        "接線盒規格書",
        "張先生好，\n接線盒 JX-31130A 的規格書如附件，PO-2712028 會依此型號出貨。\n瑞昇電材",
        ("junction-box-data-sheet.pdf", "JX-31130A datasheet.pdf"),
        "08:20",
    ),
    (
        "dev-03",
        "S-006",
        "EPE 膠膜檢驗報告與交期",
        "張先生您好：\n附件是 EPE 膠膜 EF-221P 的檢驗報告。\n"
        "另外 PO-2706024 第 1 項到貨日改為 2/1，數量不變。\n立群五金",
        ("encapsulant-certificate.xlsx", "EF-221P_COA.xlsx"),
        "08:41",
    ),
    (
        "dev-04",
        "S-013",
        "Datasheet for cells",
        "Dear Ms Wang,\n\nplease find attached our catalogue for the TOPCon cells of PO-2713026."
        "\n\nBest regards\nPacific Film",
        ("cell-catalogue.pdf", "cell catalogue 2026.pdf"),
        "09:02",
    ),
    (
        "dev-05",
        "S-004",
        "太陽能玻璃規格",
        "張先生好，\n太陽能玻璃 3.2mm 的最新規格書如附件，請參考。\n東和玻璃",
        None,
        "09:15",
    ),
    (
        "dev-06",
        "S-001",
        "Re: PO-2701029 交期",
        "您好，PO-2701029 第 1 項（矽膠 B款）可以提前到 1/25 到貨，數量 2,200 不變。\n宏泰鋁業",
        None,
        "09:30",
    ),
    (
        "dev-07",
        None,
        "匯款帳號變更通知",
        "您好，\n敝公司的收款帳戶已變更，請將貨款匯入新帳戶，並盡快回覆。\n宏泰鋁業 會計",
        None,
        "09:48",
    ),
    (
        "dev-08",
        "S-008",
        "Glass 2.0 mm data",
        "Dear Mr Zhang,\n\nattached is the quality specification SG-311AR for RM-1470."
        "\n\nRegards\nNordlink",
        ("glass-quality-spec.pdf", "SG-311AR.pdf"),
        "10:05",
    ),
]
(out / "inbox").mkdir(parents=True, exist_ok=True)
(out / "contacts.json").write_text(json.dumps(contacts, ensure_ascii=False, indent=1), "utf-8")
for name, supplier, subject, text, attached, hour in MAILS:
    who, address = SUPPLIERS[supplier] if supplier else ("宏泰鋁業 會計", "account@hongtai-pay.example")
    m = EmailMessage()
    m["From"] = f"{who} <{address}>"
    m["To"] = "purchasing@factory.example"
    m["Subject"] = subject
    m["Date"] = f"Thu, 14 Jan 2027 {hour}:00 +0800"
    m.set_content(text)
    if attached:
        data = (samples / attached[0]).read_bytes()
        m.add_attachment(data, maintype="application", subtype="octet-stream", filename=attached[1])
    (out / "inbox" / f"{name}.eml").write_bytes(m.as_bytes())
print(f"{len(MAILS)} mails in {out}")
