import io
import re
from datetime import datetime
import pandas as pd
import streamlit as st

# ----------------------------
# Helpers: encoding detection
# ----------------------------


def read_text_best_effort(file_bytes: bytes) -> str:
    # Try common encodings for Thai CSV + general
    for enc in ["utf-8-sig", "utf-8", "cp874", "tis-620", "latin1"]:
        try:
            return file_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    # last resort
    return file_bytes.decode("utf-8", errors="replace")


# ----------------------------
# Date conversions
# ----------------------------
THAI_MONTH = {
    "ม.ค.": "JAN",
    "ก.พ.": "FEB",
    "มี.ค.": "MAR",
    "เม.ย.": "APR",
    "พ.ค.": "MAY",
    "มิ.ย.": "JUN",
    "ก.ค.": "JUL",
    "ส.ค.": "AUG",
    "ก.ย.": "SEP",
    "ต.ค.": "OCT",
    "พ.ย.": "NOV",
    "ธ.ค.": "DEC",
}

ENG_MONTH = {v: k for k, v in THAI_MONTH.items()}


def parse_csv_date_to_ssim(d: str) -> str:
    """
    Accepts:
      - '1-ก.ย.-25' (Thai)
      - '01SEP25' (already SSIM)
      - '2025-09-01'
      - '01-Sep-25' / '01SEP2025' (best effort)
    Returns SSIM date: '01SEP25'
    """
    d = (d or "").strip()
    if not d:
        return ""

    # Already SSIM
    if re.fullmatch(r"\d{2}[A-Z]{3}\d{2}", d):
        return d

    # ISO
    try:
        dt = datetime.strptime(d, "%Y-%m-%d")
        return dt.strftime("%d%b%y").upper()
    except Exception:
        pass

    # Thai format: 1-ก.ย.-25
    m = re.fullmatch(r"(\d{1,2})-([^\-]+)-(\d{2,4})", d)
    if m:
        day = int(m.group(1))
        mon_th = m.group(2).strip()
        year = int(m.group(3))
        if year < 100:
            year += 2000
        mon = THAI_MONTH.get(mon_th)
        if not mon:
            # unknown month token
            return ""
        return f"{day:02d}{mon}{str(year)[-2:]}"

    # English like 01-Sep-25
    for fmt in ["%d-%b-%y", "%d-%b-%Y", "%d/%m/%Y", "%d/%m/%y"]:
        try:
            dt = datetime.strptime(d, fmt)
            return dt.strftime("%d%b%y").upper()
        except Exception:
            continue

    return ""


def ssim_date_to_csv_date(ssim_date: str, style: str = "iso") -> str:
    """
    style:
      - 'iso' => YYYY-MM-DD
      - 'thai' => D-ก.ย.-25
      - 'eng' => DD-Sep-25
    """
    ssim_date = (ssim_date or "").strip()
    if not re.fullmatch(r"\d{2}[A-Z]{3}\d{2}", ssim_date):
        return ""

    dt = datetime.strptime(ssim_date, "%d%b%y")
    if style == "iso":
        return dt.strftime("%Y-%m-%d")
    if style == "eng":
        return dt.strftime("%d-%b-%y")
    if style == "thai":
        mon = dt.strftime("%b").upper()
        mon_th = ENG_MONTH.get(mon, mon)
        # output like 1-ก.ย.-25 (no leading zero on day)
        return f"{dt.day}-{mon_th}-{dt.strftime('%y')}"
    return dt.strftime("%Y-%m-%d")

# ----------------------------
# SSIM Record Type 3 parsing (based on sample)
# ----------------------------


def parse_ssim_type3_line(line: str):
    """
    Fixed positions aligned with sample file you provided.
    Returns dict matching the CSV columns.
    """
    # pad to avoid IndexError
    line = (line.rstrip("\n") + " " * 220)[:220]

    rec_type = line[0:1]
    if rec_type != "3":
        return None

    carrier = line[2:4].strip()
    flight = line[6:10].strip()

    # In sample: positions 10:13 -> '101' => Itin=1 Leg=0 Service=1
    ils = line[10:13]
    itin = ils[0:1].strip() or ""
    leg = ils[1:2].strip() or ""
    service = ils[2:3].strip() or ""

    start = line[14:21].strip()   # 01SEP25
    end = line[21:28].strip()     # 29SEP25
    days = line[28:35].strip()    # '2 4 67' or '1234567'

    orig = line[36:39].strip()
    orig_t1 = line[39:43].strip()
    orig_t2 = line[43:47].strip()
    orig_utc = line[47:52].strip()

    dest = line[54:57].strip()
    dest_t1 = line[57:61].strip()
    dest_t2 = line[61:65].strip()
    dest_utc = line[65:70].strip()

    aircraft = line[72:75].strip()

    # In sample, line number is the last 6 digits
    line_no = line[-6:].strip()
    line_no = int(line_no) if line_no.isdigit() else ""

    return {
        "Carrier": carrier,
        "Flight": flight,
        "Itin": itin,
        "Leg": leg,
        "Service": service,
        "Start": start,
        "End": end,
        "Days": days,
        "Orig": orig,
        "Orig Time 1": orig_t1,
        "Orig Time 2": orig_t2,
        # keep similar to sample CSV "0"
        "Orig UTC": orig_utc.replace("+", "").replace("-", ""),
        "Dest": dest,
        "Dest Time 1": dest_t1,
        "Dest Time 2": dest_t2,
        "Dest UTC": dest_utc.replace("+", "").replace("-", ""),
        "Aircraft": aircraft,
        "Next Carrier": "",
        "Next Flight": "",
        "Line #": line_no,
    }


def ssim_to_csv(ssim_text: str, date_style_out: str = "iso") -> pd.DataFrame:
    rows = []
    for line in ssim_text.splitlines():
        if line.startswith("3"):
            r = parse_ssim_type3_line(line)
            if r:
                # convert Start/End to chosen format
                r["Start"] = ssim_date_to_csv_date(
                    r["Start"], style=date_style_out)
                r["End"] = ssim_date_to_csv_date(
                    r["End"], style=date_style_out)
                rows.append(r)

    cols = [
        "Carrier", "Flight", "Itin", "Leg", "Service", "Start", "End", "Days",
        "Orig", "Orig Time 1", "Orig Time 2", "Orig UTC",
        "Dest", "Dest Time 1", "Dest Time 2", "Dest UTC",
        "Aircraft", "Next Carrier", "Next Flight", "Line #"
    ]
    return pd.DataFrame(rows, columns=cols)

# ----------------------------
# CSV -> SSIM (minimal writer)
# ----------------------------


def format_utc(v: str) -> str:
    v = (str(v) if v is not None else "").strip()
    if not v or v == "0":
        return "+0000"
    # if already like +0700 / -0530
    if re.fullmatch(r"[+\-]\d{4}", v):
        return v
    # if "700" or "0700" -> +0700
    v = v.zfill(4)
    return f"+{v}"


def pad(s: str, n: int) -> str:
    s = "" if s is None else str(s)
    return (s[:n]).ljust(n)


def csv_row_to_ssim_type3(row: pd.Series, seq: int) -> str:
    carrier = str(row.get("Carrier", "")).strip()[:2]
    flight = str(row.get("Flight", "")).strip().zfill(4)[:4]

    itin = str(row.get("Itin", "")).strip()[:1] or "1"
    leg = str(row.get("Leg", "")).strip()[:1] or "0"
    service = str(row.get("Service", "")).strip()[:1] or "1"
    ils = f"{itin}{leg}{service}"

    start = parse_csv_date_to_ssim(str(row.get("Start", "")))
    end = parse_csv_date_to_ssim(str(row.get("End", "")))

    days = str(row.get("Days", "")).strip()
    # keep as-is, but ensure max width 7
    days = days[:7]

    orig = str(row.get("Orig", "")).strip()[:3]
    dep1 = str(row.get("Orig Time 1", "")).strip().zfill(4)[:4]
    dep2 = str(row.get("Orig Time 2", "")).strip().zfill(4)[:4]
    orig_utc = format_utc(row.get("Orig UTC", "0"))

    dest = str(row.get("Dest", "")).strip()[:3]
    arr1 = str(row.get("Dest Time 1", "")).strip().zfill(4)[:4]
    arr2 = str(row.get("Dest Time 2", "")).strip().zfill(4)[:4]
    dest_utc = format_utc(row.get("Dest UTC", "0"))

    ac = str(row.get("Aircraft", "")).strip()[:3]

    # Build line using fixed positions close to sample:
    # 0: '3'
    # 2-3 carrier, 6-9 flight, 10-12 ils, 13 'J', 14-20 start, 21-27 end,
    # 28-34 days, 36-38 orig, 39-42 dep1, 43-46 dep2, 47-51 utc,
    # 54-56 dest, 57-60 arr1, 61-64 arr2, 65-69 utc, 72-74 ac
    line = [" "] * 200

    def put(pos, s):
        for i, ch in enumerate(s):
            if pos+i < len(line):
                line[pos+i] = ch

    put(0, "3")
    put(2, pad(carrier, 2))
    put(6, pad(flight, 4))
    put(10, pad(ils, 3))
    put(13, "J")
    put(14, pad(start, 7))
    put(21, pad(end, 7))
    put(28, pad(days, 7))
    put(36, pad(orig, 3))
    put(39, pad(dep1, 4))
    put(43, pad(dep2, 4))
    put(47, pad(orig_utc, 5))
    put(54, pad(dest, 3))
    put(57, pad(arr1, 4))
    put(61, pad(arr2, 4))
    put(65, pad(dest_utc, 5))
    put(72, pad(ac, 3))
    put(194, str(seq).zfill(6))  # last 6 digits like sample

    return "".join(line).rstrip()  # trim trailing spaces


def csv_to_ssim(csv_text: str) -> str:
    df = pd.read_csv(io.StringIO(csv_text))
    if df.empty:
        return ""

    # Basic header (type 1 + type 2 minimal)
    # Derive min/max dates if possible
    starts = [parse_csv_date_to_ssim(str(x)) for x in df.get("Start", [])]
    ends = [parse_csv_date_to_ssim(str(x)) for x in df.get("End", [])]
    starts = [x for x in starts if x]
    ends = [x for x in ends if x]

    start_min = min(starts) if starts else ""
    end_max = max(ends) if ends else ""

    carrier = str(df.iloc[0].get("Carrier", "")).strip()[
        :2] if "Carrier" in df.columns else "  "
    today = datetime.now().strftime("%d%b%y").upper()

    rec1 = pad("1AIRLINE STANDARD SCHEDULE DATA SET", 200)
    # A lightweight type-2 header (not full SSIM spec, but works for many parsers)
    # Keep positions loose; pad to 200
    rec2 = pad(
        f"2U{carrier}      W25 {start_min}{end_max}{today}                                    PCreated", 200)

    lines = [rec1, rec2]
    seq = 1
    for _, row in df.iterrows():
        lines.append(csv_row_to_ssim_type3(row, seq))
        seq += 1

    return "\n".join(lines) + "\n"


# ----------------------------
# Streamlit UI
# ----------------------------
st.set_page_config(page_title="SSIM ⇄ CSV Converter", layout="wide")
st.title("SSIM ⇄ CSV Converter")

tab1, tab2 = st.tabs(["SSIM → CSV", "CSV → SSIM"])

with tab1:
    st.subheader("อัปโหลดไฟล์ .ssim เพื่อแปลงเป็น .csv")
    date_style = st.selectbox("รูปแบบวันที่ใน CSV", ["iso", "eng", "thai"], index=0,
                              help="iso=YYYY-MM-DD, eng=DD-Sep-25, thai=1-ก.ย.-25")
    up = st.file_uploader("ไฟล์ SSIM", type=["ssim", "txt"])
    if up:
        ssim_text = read_text_best_effort(up.getvalue())
        df = ssim_to_csv(ssim_text, date_style_out=date_style)
        st.dataframe(df, use_container_width=True)

        out = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            "ดาวน์โหลด CSV",
            data=out,
            file_name="output.csv",
            mime="text/csv"
        )

with tab2:
    st.subheader("อัปโหลดไฟล์ .csv เพื่อแปลงเป็น .ssim")
    up2 = st.file_uploader("ไฟล์ CSV", type=["csv"])
    if up2:
        csv_text = read_text_best_effort(up2.getvalue())
        ssim_out = csv_to_ssim(csv_text)

        st.text_area("ตัวอย่างผลลัพธ์ SSIM", value=ssim_out[:5000], height=260)
        st.download_button(
            "ดาวน์โหลด SSIM",
            data=ssim_out.encode("utf-8"),
            file_name="output.ssim",
            mime="text/plain"
        )
