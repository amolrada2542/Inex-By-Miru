#!/usr/bin/env python3
"""ดึง NAV และปันผลกองทุนรวมจาก SEC Open API เก็บเป็น fund-data.json (ใช้ได้เฉพาะ standard library)
ต้องตั้งค่า environment: SEC_KEY (เก็บใน GitHub Secrets) """
import json, os, re, sys, time, urllib.request, urllib.error, urllib.parse
from datetime import datetime, timedelta, timezone

BASE = os.environ.get("SEC_BASE", "https://api.sec.or.th")
KEY = os.environ.get("SEC_KEY", "")
NAV_PATH = "/v2/fund/daily-info/nav"
SET_PATH = os.environ.get("SET_PATH", "/v2/fund/factsheet/subscription-redemption-periods")
FEE_PATH = os.environ.get("FEE_PATH", "/v2/fund/general-info/mutual-fund-fees")
FEE2_PATH = os.environ.get("FEE2_PATH", "/v2/fund/factsheet/fees")
# endpoint ต่อไปนี้ยังไม่ทราบชื่อ: ตั้งค่าผ่าน GitHub Variables หรือแก้ตรงนี้ (เว้นว่าง = ข้าม)
RISK_PATH = os.environ.get("RISK_PATH", "")
SPEC_PATH = os.environ.get("SPEC_PATH") or "/v2/fund/general-info/specifications"
ALLOC_PATH = os.environ.get("ALLOC_PATH", "")
TOP_PATH = os.environ.get("TOP_PATH", "")
PROFILE_PATH = os.environ.get("PROFILE_PATH", "/v2/fund/general-info/profiles")
PROFILE_SCAN_PAGES = int(os.environ.get("PROFILE_SCAN_PAGES") or 150)  # จำนวนหน้าสูงสุดที่ไล่หาชื่อกองทุนในทะเบียน
FUNDS_FILE = os.environ.get("FUNDS_FILE", "funds.txt")
NAV_DIR = os.environ.get("NAV_DIR", "nav")
DIV_PATH = os.environ.get("DIV_PATH", "/v2/fund/daily-info/dividend-history")
MAX_PAGES = 600
NAV_SNAP_DAYS = int(os.environ.get("NAV_SNAP_DAYS") or 4)  # จำนวนวันทำการที่นำมารวม
NAV_DAYS = int(os.environ.get("NAV_DAYS") or 1100)  # กราฟย้อนหลังประมาณ 3 ปี
OUT = os.environ.get("OUT", "fund-data.json")


def get(url):
    req = urllib.request.Request(url, headers={"Ocp-Apim-Subscription-Key": KEY})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(3 * (attempt + 1))
                continue
            try:
                body = e.read().decode("utf-8", "replace")[:400]
            except Exception:
                body = ""
            print("HTTP", e.code, url.split("?")[0], "|", urllib.parse.urlparse(url).query, "|", body)
            raise
        except urllib.error.URLError:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("เรียก API ไม่สำเร็จ: " + url)


def pages(path, params):
    """วนอ่านทุกหน้า รองรับชื่อพารามิเตอร์ cursor หรือ next_cursor"""
    cp, cur, first = "next_cursor", "", ""
    n = 0
    while n < MAX_PAGES:
        q = dict(params)
        q.setdefault("page_size", 100)
        if cur:
            q[cp] = cur
        j = get(BASE + path + ("?" + urllib.parse.urlencode(q) if q else ""))
        items = j.get("items") or []
        key0 = json.dumps(items[0], sort_keys=True) if items else ""
        if n == 1 and cur and cp == "cursor" and key0 == first:
            cp = "next_cursor"
            cur = j.get("next_cursor") or ""
            n = 0
            first = ""
            continue
        if n == 0:
            first = key0
        yield items
        n += 1
        cur = j.get("next_cursor")
        if not cur or not items:
            return


def safe_name(k):
    return re.sub(r"[^A-Z0-9_.-]", "_", k.upper())


def safe(path, params):
    """อ่านทุกหน้าของ endpoint โดยไม่ให้ข้อผิดพลาดหยุดงานทั้งหมด"""
    out = []
    try:
        for items in pages(path, params):
            out.extend(items)
    except Exception as e:
        print("ข้าม", path, params.get("proj_id", ""), e)
    return out


def latest(items):
    """เลือกเฉพาะแถวของช่วง start_date ล่าสุด"""
    if not items:
        return []
    m = max(str(x.get("start_date") or "") for x in items)
    return [x for x in items if str(x.get("start_date") or "") == m]


def up(v):
    return str(v or "").strip().upper()


def plain(h, n=260):
    t = re.sub(r"<br\s*/?>|</p>", " ", str(h or ""))
    t = re.sub(r"<[^>]+>", "", t).replace("&nbsp;", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n] + ("…" if len(t) > n else "")


def prof_page(params):
    """อ่านหน้าแรกของทะเบียนกองทุน (profiles) ตามตัวกรองที่ส่งไป"""
    try:
        j = get(BASE + PROFILE_PATH + "?" + urllib.parse.urlencode(dict(params, page_size=100)))
        return j.get("items") or []
    except Exception as e:
        print("ข้ามทะเบียนกองทุน", params, e)
        return []


def prof_info(x):
    co = re.sub(r"^บริษัทหลักทรัพย์จัดการกองทุน\s*|\s*จำกัด(\s*\(มหาชน\))?$", "", str(x.get("comp_name_th") or "")).strip()
    row = {"name": x.get("proj_name_th"), "nameEn": x.get("proj_name_en"), "co": co, "cat": x.get("policy_desc"),
           "coEn": re.sub(r"\s*((PUBLIC )?COMPANY LIMITED|LIMITED|LTD\.?)\s*$", "", str(x.get("comp_name_en") or ""), flags=re.I).title().strip(),
           "fx": x.get("exchange_rate_protection_policy"), "st": x.get("fund_status"),
           "sec": x.get("fund_class_tax_incentive_type"), "pol": plain(x.get("investment_policy_desc"))}
    if x.get("feederfund_master_fund"):
        row["feed"] = [x.get("feederfund_master_fund"), x.get("feederfund_country")]
    return {a: b for a, b in row.items() if b not in (None, "", [])}


def main():
    if not KEY:
        sys.exit("ไม่พบ SEC_KEY")
    today = datetime.now(timezone(timedelta(hours=7))).date()
    nav, navd, nav_date, pid_of = {}, {}, "", {}
    abbr_of, cls_of, prof, shown_keys, scanned = {}, {}, {}, [], []
    have = 0
    # รวม NAV หลายวัน: กองทุนต่างประเทศประกาศช้ากว่ากองทุนอื่น จึงใช้ค่าล่าสุดของแต่ละกองทุน
    for d in range(0, 14):
        if have >= NAV_SNAP_DAYS:
            break
        day = (today - timedelta(days=d)).isoformat()
        n0 = len(nav)
        try:
            for items in pages(NAV_PATH, {"start_nav_date": day, "end_nav_date": day}):
                for x in items:
                    k = str(x.get("fund_class_name") or "").strip().upper()
                    v = x.get("last_val")
                    if k and isinstance(v, (int, float)) and v > 0:
                        if k not in nav:
                            nav[k] = round(float(v), 4)
                            navd[k] = day
                        if x.get("proj_id") and k not in pid_of:
                            pid_of[k] = x["proj_id"]
                    if k and isinstance(v, (int, float)) and v > 0:
                        for ak in ("class_abbr_name", "proj_abbr_name"):
                            ab = up(x.get(ak))
                            if ab and ab not in abbr_of:
                                abbr_of[ab] = (x.get("proj_id"), k, round(float(v), 4), day)
                    if not shown_keys:
                        shown_keys.append(1)
                        print("ฟิลด์ในข้อมูล NAV:", ", ".join(sorted(x.keys())))
        except Exception as e:
            print("ข้ามวันที่", day, e)
            continue
        if len(nav) > n0:
            have += 1
            if not nav_date:
                nav_date = day
    if not nav:
        sys.exit("ไม่พบข้อมูล NAV ใน 14 วันล่าสุด")
    since = (today - timedelta(days=800)).isoformat()
    div = {}
    try:
        for items in pages(DIV_PATH, {}):
            for x in items:
                k = str(x.get("class_abbr_name") or "").strip().upper()
                v = x.get("dividend_value")
                pd = str(x.get("dividend_date") or "")[:10]
                bc = str(x.get("book_close_date") or "")[:10]
                if k and pd >= since and isinstance(v, (int, float)) and v > 0:
                    div.setdefault(k, []).append([bc, pd, round(float(v), 6)])
    except Exception as e:
        print("ข้ามข้อมูลปันผล:", e)
    for k in div:
        div[k].sort(key=lambda r: r[1])
    # รายชื่อกองทุนที่ต้องการข้อมูลละเอียดและกราฟ (ไฟล์ funds.txt บรรทัดละ 1 ชนิดหน่วยลงทุน)
    def resolve(k):
        """หาชื่อที่ไม่ตรงกับชนิดหน่วยลงทุน: ลองชื่อย่อใน NAV แล้วค่อยค้นทะเบียนกองทุน"""
        if k in abbr_of:
            pid, cls, v, day = abbr_of[k]
            nav[k], navd[k], cls_of[k] = v, day, cls
            if pid:
                pid_of[k] = pid
            print("พบ", k, "จากชื่อย่อ · ชนิดหน่วย", cls)
            return True
        rows = [x for x in prof_page({"proj_abbr_name": k}) if k in (up(x.get("proj_abbr_name")), up(x.get("fund_class_name")))]
        if not rows and PROFILE_SCAN_PAGES > 0:
            if not scanned:
                print("ไล่ค้นทะเบียนกองทุนทั้งหมด (อาจใช้เวลาหลายนาที)")
                try:
                    n = 0
                    for items in pages(PROFILE_PATH, {}):
                        scanned.extend(items)
                        n += 1
                        if n >= PROFILE_SCAN_PAGES:
                            break
                except Exception as e:
                    print("หยุดไล่ทะเบียน:", e)
            rows = [x for x in scanned if k in (up(x.get("proj_abbr_name")), up(x.get("fund_class_name")))]
        rows = [x for x in rows if x.get("proj_id")]
        if not rows:
            return False
        rows.sort(key=lambda x: (x.get("fund_status") != "Registered", str(x.get("fund_class_name")).lower() != "main"))
        x = rows[0]
        pid = x["proj_id"]
        classes = sorted({up(r.get("fund_class_name")) for r in rows if r.get("proj_id") == pid})
        cls = "MAIN" if "MAIN" in classes else (k if k in classes else classes[0])
        x = next((r for r in rows if r.get("proj_id") == pid and up(r.get("fund_class_name")) == cls), x)
        if len(classes) > 1:
            print(k, "มีหลายชนิดหน่วยลงทุน:", ", ".join(classes), "· ใช้", cls, "(ถ้าต้องการชนิดอื่น ให้ใส่ชื่อชนิดหน่วยนั้นใน funds.txt)")
        since14 = (today - timedelta(days=14)).isoformat()
        best = None
        for y in safe(NAV_PATH, {"proj_id": pid, "start_nav_date": since14, "end_nav_date": today.isoformat()}):
            d, v = str(y.get("nav_date") or "")[:10], y.get("last_val")
            if up(y.get("fund_class_name")) in (cls, k) and isinstance(v, (int, float)) and v > 0 and (best is None or d > best[0]):
                best = (d, round(float(v), 4))
        if not best:
            print("พบ", k, "ในทะเบียน (", x.get("proj_name_th"), ") แต่ยังไม่มี NAV ย้อนหลัง 14 วัน · สถานะ", x.get("fund_status"))
            return False
        nav[k], navd[k], pid_of[k], cls_of[k] = best[1], best[0], pid, cls
        prof[k] = prof_info(x)
        print("พบ", k, "ในทะเบียน ·", x.get("proj_name_th"), "· ชนิดหน่วย", cls)
        return True

    listed = []
    try:
        for ln in open(FUNDS_FILE, encoding="utf-8"):
            k = ln.split("#")[0].strip().upper()
            if not k:
                continue
            if k not in nav:
                resolve(k)
            if k in nav:
                if k not in listed:
                    listed.append(k)
            else:
                # ชื่อใน funds.txt ไม่ตรงกับชื่อชนิดหน่วยลงทุนของ ก.ล.ต. แสดงชื่อใกล้เคียงให้เลือกแก้
                head = re.split(r"[(\-]", k)[0][:6]
                near = sorted(n for n in nav if head and head in n)[:10]
                print("ไม่พบชื่อ", k, "ใน ก.ล.ต. · ชื่อใกล้เคียง:", ", ".join(near) or "-")
    except OSError:
        print("ไม่พบไฟล์", FUNDS_FILE)
    sett, fee, fees, info = {}, {}, {}, {}
    os.makedirs(NAV_DIR, exist_ok=True)
    for k in listed:
        pid = pid_of.get(k)
        if not pid:
            continue
        # ระยะเวลารับเงินขายคืน (T+n) ใช้ช่วงล่าสุด
        best = None
        for x in safe(SET_PATH, {"proj_id": pid}):
            if x.get("type") != "redemption" or str(x.get("fund_class_name") or "").strip().upper() != cls_of.get(k, k):
                continue
            m = re.match(r"\s*T\s*\+\s*(\d+)", str(x.get("settlement_period") or ""))
            sd = str(x.get("start_date") or "")
            if m and (best is None or sd >= best[0]):
                best = (sd, [int(m.group(1)), "nav" if "NAV" in str(x.get("settlement_period")) else "order"])
        if best:
            sett[k] = best[1]
        # ค่าธรรมเนียมรวมต่อปี
        tot = mg = None
        for x in safe(FEE_PATH, {"proj_id": pid}):
            if str(x.get("fund_class_name") or "").strip().upper() != cls_of.get(k, k) or not isinstance(x.get("rate"), (int, float)):
                continue
            d = str(x.get("fee_type_desc") or "")
            if "Total Fee" in d:
                tot = float(x["rate"])
            elif "Management Fee" in d:
                mg = float(x["rate"])
        if tot is None:
            tot = mg
        if tot is not None:
            fee[k] = round(tot, 4)
        # ค่าธรรมเนียมจากหนังสือชี้ชวน: ใช้แถวที่ start_date ล่าสุดของแต่ละประเภท
        lt = {}
        for x in safe(FEE2_PATH, {"proj_id": pid}):
            if str(x.get("fund_class_name") or "").strip().upper() != cls_of.get(k, k) or not isinstance(x.get("rate"), (int, float)):
                continue
            d = str(x.get("fee_type_desc") or "")
            key = "y" if "Total Fee" in d else "f" if "Front-end" in d else "b" if "Back-end" in d else ""
            sd = str(x.get("start_date") or "")
            if key and (key not in lt or sd >= lt[key][0]):
                av = x.get("actual_value")
                val = float(av) if key == "y" and isinstance(av, (int, float)) and av > 0 else float(x["rate"])
                lt[key] = (sd, val)
        if lt:
            fees[k] = {a: round(v[1], 4) for a, v in lt.items()}
        row = dict(prof.get(k) or {})
        if not row:
            ps = [x for x in prof_page({"proj_id": pid}) if x.get("proj_id") == pid]
            ps.sort(key=lambda x: str(x.get("fund_class_name") or "").strip().upper() != cls_of.get(k, k))
            if ps:
                row = prof_info(ps[0])
        if RISK_PATH:
            r = latest(safe(RISK_PATH, {"proj_id": pid}))
            if r:
                row["risk"] = str(r[0].get("risk_spectrum") or "")
        if SPEC_PATH:
            sp = sorted({str(x.get("spec_code")) for x in safe(SPEC_PATH, {"proj_id": pid})
                         if str(x.get("fund_class_name") or "").strip().upper() in (cls_of.get(k, k), "MAIN")})
            if sp:
                row["spec"] = sp
        if ALLOC_PATH:
            r = latest(safe(ALLOC_PATH, {"proj_id": pid}))
            if r:
                row["alloc"] = [[x.get("asset_name"), x.get("asset_ratio")] for x in sorted(r, key=lambda z: z.get("asset_seq") or 0)]
                row["asOf"] = str(r[0].get("start_date") or "")[:10]
        if TOP_PATH:
            r = latest(safe(TOP_PATH, {"proj_id": pid}))
            if r:
                row["top"] = [[x.get("asset_name"), x.get("asset_ratio")] for x in sorted(r, key=lambda z: z.get("asset_seq") or 0)][:5]
        if row:
            info[k] = row
        # NAV ย้อนหลัง 3 ปี
        pts = {}
        # แบ่งดึงทีละไม่เกิน 365 วัน เผื่อ API จำกัดช่วงวันที่ต่อครั้ง
        end_d = today
        start_all = today - timedelta(days=NAV_DAYS)
        while end_d >= start_all:
            st_d = max(start_all, end_d - timedelta(days=364))
            for x in safe(NAV_PATH, {"proj_id": pid, "start_nav_date": st_d.isoformat(), "end_nav_date": end_d.isoformat()}):
                if str(x.get("fund_class_name") or "").strip().upper() != cls_of.get(k, k):
                    continue
                v, d = x.get("last_val"), str(x.get("nav_date") or "")[:10]
                if d and isinstance(v, (int, float)) and v > 0:
                    pts[d] = round(float(v), 4)
            end_d = st_d - timedelta(days=1)
            time.sleep(0.2)
        if pts:
            ds = sorted(pts)
            with open(os.path.join(NAV_DIR, safe_name(k) + ".json"), "w", encoding="utf-8") as f:
                json.dump({"d": ds, "v": [pts[d] for d in ds]}, f, separators=(",", ":"))
        time.sleep(0.2)
    out = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "navDate": nav_date, "nav": nav, "navd": navd, "div": div, "set": sett, "fee": fee, "fees": fees, "info": info, "listed": listed}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print("NAV", len(nav), "กองทุน วันที่", nav_date, "· ปันผล", sum(len(v) for v in div.values()), "รายการ · T+n", len(sett), "กองทุน")


if __name__ == "__main__":
    main()
