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


def _parse_offset_minutes(value: str):
    text = (value or "").strip()
    if not text:
        return None
    m = re.fullmatch(r"([+\\-]?)(\\d{1,4})", text)
    if not m:
        return None
    sign = -1 if m.group(1) == "-" else 1
    digits = m.group(2).zfill(4)
    hours = int(digits[:2])
    minutes = int(digits[2:])
    return sign * (hours * 60 + minutes)


def _time_to_minutes(value: str):
    text = re.sub(r"\\D", "", value or "")
    if len(text) < 3:
        return None
    digits = text.zfill(4)[:4]
    hours = int(digits[:2])
    minutes = int(digits[2:])
    return (hours * 60 + minutes) % (24 * 60)


def _minutes_to_time(total: int) -> str:
    total = total % (24 * 60)
    hours = total // 60
    minutes = total % 60
    return f"{hours:02d}{minutes:02d}"


DEFAULT_LOCAL_OFFSET = "+0700"


def _effective_offset(offset: str):
    parsed = _parse_offset_minutes(offset)
    if parsed is None:
        return _parse_offset_minutes(DEFAULT_LOCAL_OFFSET)
    # If source says +0000, assume Thailand local time (+0700) per request.
    if parsed == 0:
        return _parse_offset_minutes(DEFAULT_LOCAL_OFFSET)
    return parsed


def _utc_to_local_time(utc_time: str, offset: str) -> str:
    minutes = _time_to_minutes(utc_time)
    offset_minutes = _effective_offset(offset)
    if minutes is None or offset_minutes is None:
        return (utc_time or "").strip()
    return _minutes_to_time(minutes + offset_minutes)


def _local_to_utc_time(local_time: str, offset: str) -> str:
    minutes = _time_to_minutes(local_time)
    offset_minutes = _parse_offset_minutes(DEFAULT_LOCAL_OFFSET)
    if minutes is None or offset_minutes is None:
        return (local_time or "").strip().zfill(4)[:4]
    # TH local time -> UTC = local - 7 hours (fixed +0700)
    return _minutes_to_time(minutes - offset_minutes)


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

    # In sample, line number is the last 6 digits (positions 194-199)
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
        # Import file is already in Thai local time
        "Orig Time 1": orig_t1,
        "Orig Time 2": orig_t2,
        "Orig UTC": orig_utc or DEFAULT_LOCAL_OFFSET,
        "Dest": dest,
        "Dest Time 1": dest_t1,
        "Dest Time 2": dest_t2,
        "Dest UTC": dest_utc or DEFAULT_LOCAL_OFFSET,
        "Aircraft": aircraft,
        "Next Carrier": line[138:140].strip(),
        "Next Flight": line[141:145].strip(),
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
# CSV -> SSIM (writer to match sample pattern)
# ----------------------------


def format_utc(v: str) -> str:
    v = (str(v) if v is not None else "").strip()
    if not v or v == "0":
        return "+0000"
    # if already like +0700 / -0530
    if re.fullmatch(r"[+\\-]\\d{4}", v):
        return v
    # if "700" or "0700" -> +0700
    v = re.sub(r"\\D", "", v).zfill(4)[:4]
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
    orig_utc = format_utc(row.get("Orig UTC", "0"))
    dep1 = _local_to_utc_time(str(row.get("Orig Time 1", "")).strip(), orig_utc)
    dep2 = _local_to_utc_time(str(row.get("Orig Time 2", "")).strip(), orig_utc)

    dest = str(row.get("Dest", "")).strip()[:3]
    dest_utc = format_utc(row.get("Dest UTC", "0"))
    arr1 = _local_to_utc_time(str(row.get("Dest Time 1", "")).strip(), dest_utc)
    arr2 = _local_to_utc_time(str(row.get("Dest Time 2", "")).strip(), dest_utc)

    ac = str(row.get("Aircraft", "")).strip()[:3]
    onward_carrier = str(row.get("Next Carrier", "")).strip()[:2]
    onward_flight = str(row.get("Next Flight", "")).strip()[:4]

    # Build line using fixed positions matching the sample file (length 200).
    line = [" "] * 200

    def put(pos, s):
        for i, ch in enumerate(s):
            if pos + i < len(line):
                line[pos + i] = ch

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
    # Export = UTC time, always write UTC offset as +0000
    put(47, pad("+0000", 5))
    put(54, pad(dest, 3))
    put(57, pad(arr1, 4))
    put(61, pad(arr2, 4))
    put(65, pad("+0000", 5))
    put(72, pad(ac, 3))
    # Onward carrier/flight (positions 138-144, flight width 4 right-aligned)
    # if onward_carrier or onward_flight:
    #     put(138, pad(onward_carrier, 2))
    #     put(141, str(onward_flight).rjust(4)[:4]) 
    put(194, str(seq).zfill(6))  # last 6 digits like sample

    # Keep fixed-width line length so each data block is the same size.
    return "".join(line)


def _zero_line() -> str:
    return "0" * 200


def _build_type1(line_no: int) -> str:
    line = [" "] * 200
    text = "1AIRLINE STANDARD SCHEDULE DATA SET"
    for i, ch in enumerate(text):
        line[i] = ch
    # Tail in sample: "001" + line number (6 digits)
    tail = f"001{str(line_no).zfill(6)}"
    for i, ch in enumerate(tail):
        line[191 + i] = ch
    return "".join(line)


def _build_type2(carrier: str, start: str, end: str, issue: str, line_no: int) -> str:
    line = [" "] * 200

    def put(pos, s):
        for i, ch in enumerate(s):
            if pos + i < len(line):
                line[pos + i] = ch

    put(0, "2")
    put(1, "U")
    put(2, pad(carrier, 2))
    put(10, "") # เดิมเป็น 'w25'
    put(14, pad(start, 7))
    put(21, pad(end, 7))
    put(28, pad(issue, 7))
    put(71, "PConverted by PAI")
    tail = f"1802{str(line_no).zfill(6)}"
    put(190, tail)
    return "".join(line)


def _build_type5(carrier: str, last_type3: int, line_no: int) -> str:
    line = [" "] * 200

    def put(pos, s):
        for i, ch in enumerate(s):
            if pos + i < len(line):
                line[pos + i] = ch

    put(0, "5")
    put(2, pad(carrier, 2))
    tail = f"{str(last_type3).zfill(6)}E{str(line_no).zfill(6)}"
    put(187, tail)
    return "".join(line)


def csv_to_ssim(csv_text: str) -> str:
    df = pd.read_csv(io.StringIO(csv_text))
    if df.empty:
        return ""

    today = datetime.now().strftime("%d%b%y").upper()

    # Keep carrier order by first appearance
    carriers = []
    for value in df.get("Carrier", []):
        code = str(value).strip()[:2]
        if code and code not in carriers:
            carriers.append(code)

    if not carriers:
        carriers = ["  "]

    lines = []
    line_no = 1
    lines.append(_build_type1(line_no))
    line_no += 1

    # 4 zero lines after type 1
    lines.extend([_zero_line() for _ in range(4)])

    for carrier in carriers:
        subset = df[df.get("Carrier", "").astype(
            str).str.strip().str[:2] == carrier]

        # Derive min/max dates for this carrier block
        starts = [parse_csv_date_to_ssim(str(x))
                  for x in subset.get("Start", [])]
        ends = [parse_csv_date_to_ssim(str(x)) for x in subset.get("End", [])]
        starts = [x for x in starts if x]
        ends = [x for x in ends if x]
        start_min = min(starts) if starts else ""
        end_max = max(ends) if ends else ""

        lines.append(_build_type2(carrier, start_min, end_max, today, line_no))
        line_no += 1

        # 4 zero lines after type 2
        lines.extend([_zero_line() for _ in range(4)])

        last_type3 = line_no
        for _, row in subset.iterrows():
            lines.append(csv_row_to_ssim_type3(row, line_no))
            last_type3 = line_no
            line_no += 1

        # 2 zero lines before type 5
        lines.extend([_zero_line() for _ in range(2)])

        lines.append(_build_type5(carrier, last_type3, line_no))
        line_no += 1

        # 4 zero lines after type 5
        lines.extend([_zero_line() for _ in range(4)])

    # Sample file ends with extra zero padding
    lines.extend([_zero_line() for _ in range(10)])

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

        st.text_area("ตัวอย่างผลลัพธ์ SSIM",
                     value=ssim_out[:25000], height=260)
        st.download_button(
            "ดาวน์โหลด SSIM",
            data=ssim_out.encode("utf-8"),
            file_name="output.ssim",
            mime="text/plain"
        )
