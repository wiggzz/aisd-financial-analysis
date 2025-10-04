import time, sys, re
import requests
import pandas as pd

BASE_URL = "https://rptsvr1.tea.texas.gov/cgi/sas/broker"
PROGRAM = "sfadhoc.new_pop_campusbox_actual24.sas"


def fetch_campus_html(campus_id, retries=3, backoff=2.0):
    # Try with only 'marykay' first
    params = {
        "_service": "marykay",
        "_program": PROGRAM,
        "_debug": "0",
        "who_box": "",
        "campus_id": str(int(campus_id)),
    }
    last_exc = None
    for attempt in range(retries):
        try:
            r = requests.get(BASE_URL, params=params, timeout=30)
            r.raise_for_status()
            return r.text
        except Exception as e:
            last_exc = e
            time.sleep(backoff * (attempt + 1))
    if last_exc is not None:
        raise last_exc
    else:
        raise Exception("Unknown error in fetch_campus_html")
    last_exc = None
    for attempt in range(retries):
        try:
            r = requests.get(BASE_URL, params=params, timeout=30)
            r.raise_for_status()
            return r.text
        except Exception as e:
            last_exc = e
            time.sleep(backoff * (attempt + 1))
    raise last_exc


def parse_campus_page(html):
    dfs = pd.read_html(html)
    if len(dfs) < 2:
        raise ValueError("Unexpected page structure; found {} tables".format(
            len(dfs)))
    header = dfs[0]
    total_membership = None
    for col in header.columns:
        ser = header[col].astype(str)
        for val in ser:
            m = re.search(r"Total Enrolled Membership:\s*(\d+)", str(val))
            if m:
                total_membership = int(m.group(1))
                break
        if total_membership is not None:
            break
    detail = dfs[1]
    cols = [str(c) for c in detail.columns]
    detail.columns = cols
    per_student_cols = [c for c in detail.columns if 'Per Student' in c]
    if not per_student_cols:
        raise ValueError(
            "Could not find 'Per Student' columns in detail table")

    def get_per_student(label_substr):
        mask = detail.apply(
            lambda row: any(label_substr.lower() in str(x).lower()
                            for x in row),
            axis=1)
        rows = detail[mask]
        for _, row in rows.iterrows():
            for c in per_student_cols:
                val = str(row[c])
                m = re.search(r"\$?([0-9,]+)", val)
                if m:
                    try:
                        return int(m.group(1).replace(",", ""))
                    except:
                        continue
        return None

    result = {
        "total_enrolled_membership":
        total_membership,
        "per_student_total":
        get_per_student("Total Expenditures"),
        "per_student_operating_payroll":
        get_per_student("Operating-Payroll"),
        "per_student_other_operating":
        get_per_student("Other Operating"),
        "per_student_non_operating":
        get_per_student("Non-Operating"),
        "per_student_instruction_11_95":
        get_per_student("Instruction (11,95)"),
        "per_student_instr_resources_12":
        get_per_student("Instructional Res/Media (12)"),
        "per_student_curr_staffdev_13":
        get_per_student("Curriculum/Staff Develop (13)"),
    }
    return result


def main(campus_csv, out_csv):
    campuses = pd.read_csv(campus_csv)
    rows = []
    first_html_printed = False
    for i, rec in campuses.iterrows():
        campus_id = rec["CAMPUS"]
        campus_name = rec["CAMPUS NAME"]
        html = None
        try:
            html = fetch_campus_html(campus_id)
            data = parse_campus_page(html)
            rows.append({
                "campus_id": int(campus_id),
                "campus_name": campus_name,
                **data
            })
            print(f"[OK] {campus_name} ({int(campus_id)})")
            time.sleep(0.8)
        except Exception as e:
            print(f"[ERR] {campus_name} ({campus_id}): {e}")
            if not first_html_printed:
                print("--- HTML response for first failed campus ---")
                if html:
                    print(html)
                else:
                    print(
                        "No HTML response received (fetch_campus_html failed)")
                print("--- END HTML ---")
                first_html_printed = True
    pd.DataFrame(rows).to_csv(out_csv, index=False)
    print(f"Saved {len(rows)} rows to {out_csv}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python scrape_tea_campusbox.py <campus_csv> <out_csv>")
        sys.exit(1)
    main(sys.argv[1], sys.argv[2])
