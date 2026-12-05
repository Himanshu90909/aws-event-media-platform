"""Real opportunity aggregator (no seed data, no API keys).

Sources (all public, company-direct or open APIs):
  * Greenhouse boards   boards-api.greenhouse.io  (Groww, Razorpay, Databricks, Anthropic, ...)
  * Lever postings      api.lever.co              (CRED, Paytm, Meesho, Zeta)
  * Remotive, Arbeitnow, RemoteOK, Jobicy         (remote / EU job APIs)
  * Devpost                                       (open hackathons)
  * MLH                                           (student hackathons)

Every item is normalised to the shape MemStore expects and is tagged with its real
source and a real apply URL. Nothing is invented: if a source is down it is simply
absent and reported in `sources`.
"""

from __future__ import annotations

import concurrent.futures as cf
import html
import json
import re
import time
import urllib.request

UA = "Mozilla/5.0 (compatible; mediaflow-jobs/1.0)"

GREENHOUSE = {
    # slug: display name
    "groww": "Groww", "razorpaysoftwareprivatelimited": "Razorpay", "databricks": "Databricks",
    "anthropic": "Anthropic", "stripe": "Stripe", "cloudflare": "Cloudflare",
    "datadog": "Datadog", "elastic": "Elastic", "mongodb": "MongoDB", "gitlab": "GitLab",
    "twilio": "Twilio", "okta": "Okta", "coinbase": "Coinbase", "figma": "Figma",
    "discord": "Discord", "robinhood": "Robinhood", "scaleai": "Scale AI", "brex": "Brex",
    "airtable": "Airtable", "asana": "Asana", "coursera": "Coursera", "duolingo": "Duolingo",
    "rubrik": "Rubrik", "slice": "Slice", "druva": "Druva", "zscaler": "Zscaler",
    "appsflyer": "AppsFlyer", "airbnb": "Airbnb", "sigmoid": "Sigmoid",
}
LEVER = {"cred": "CRED", "paytm": "Paytm", "meesho": "Meesho", "zeta": "Zeta", "mindtickle": "Mindtickle"}
ASHBY = {"sarvam": "Sarvam AI", "atlan": "Atlan", "navi": "Navi", "scaler": "Scaler"}

SKILLS = ["python", "java", "javascript", "typescript", "react", "node.js", "go", "rust", "c++",
          "kotlin", "swift", "sql", "postgresql", "mongodb", "aws", "gcp", "azure", "docker",
          "kubernetes", "terraform", "kafka", "spark", "llm", "rag", "nlp", "machine learning",
          "deep learning", "pytorch", "tensorflow", "computer vision", "genai", "fastapi",
          "django", "flask", "graphql", "redis", "system design", "data structures"]

TECH_TITLE = re.compile(
    r"engineer|developer|software|\bsde\b|\bswe\b|data|machine learning|\bml\b|\bai\b|\bllm\b|"
    r"devops|\bsre\b|security|backend|front-?end|full[- ]?stack|platform|cloud|mobile|android|\bios\b|"
    r"\bqa\b|scientist|research|programmer|infrastructure|firmware|embedded|analytics|"
    r"computer vision|nlp|python|java\b|react|golang|kubernetes|site reliability", re.I)
NON_TECH = re.compile(
    r"recruit|talent|sales|marketing|account (executive|manager)|customer (success|support)|"
    r"content|legal|counsel|finance|accountant|accounting|payroll|\bhr\b|people (ops|partner)|"
    r"brand|social media|copywrit|designer\b|design intern|learning experience|procurement|"
    r"operations (manager|associate)|business (development|analyst)|auditor|audit\b|tax\b|"
    r"administrative|office manager|executive assistant|compliance|public relations|\bpr\b|"
    r"seo\b|community manager|bdr|sdr\b|partnerships?|product (marketing|management|manager|design)", re.I)
INTERN = re.compile(r"\bintern(ship)?s?\b|\bapprentice|\btrainee|\bco-?op\b", re.I)
INDIA = re.compile(r"india|bengaluru|bangalore|hyderabad|pune|mumbai|delhi|gurugram|gurgaon|noida|chennai|kolkata|ahmedabad", re.I)
REMOTE = re.compile(r"remote|anywhere|worldwide|work from home", re.I)


def _get(url: str, timeout: float = 9):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _text(s: str | None, n: int = 600) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n]


def _skills_in(*parts: str) -> list[str]:
    hay = " ".join(parts).lower()
    out = []
    for sk in SKILLS:
        if re.search(r"(?<![a-z+#])" + re.escape(sk) + r"(?![a-z+#])", hay):
            out.append(sk)
    return out[:8]


def _epoch(v) -> float | None:
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return float(v / 1000 if v > 1e11 else v)
    try:
        return time.mktime(time.strptime(str(v)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S"))
    except Exception:
        try:
            return time.mktime(time.strptime(str(v)[:10], "%Y-%m-%d"))
        except Exception:
            return None


def _norm(source, ext_id, title, company, location, url, desc="", posted=None, jtype=None,
          category=None, remote=None, expires=None, verified=False, extra_skills=()):
    title = _text(title, 140)
    if not title or not url:
        return None
    if jtype != "HACKATHON" and (NON_TECH.search(title) or not TECH_TITLE.search(title)):
        return None
    loc = _text(location, 80) or "Remote"
    is_intern = bool(INTERN.search(title))
    jtype = jtype or ("INTERNSHIP" if is_intern else "JOB")
    if remote is None:
        remote = bool(REMOTE.search(loc))
    now = time.time()
    posted = posted or now
    skills = list(dict.fromkeys(list(extra_skills) + _skills_in(title, desc)))[:8]
    cat = category or ("Internships" if jtype == "INTERNSHIP" else
                       "Hackathons" if jtype == "HACKATHON" else "Engineering")
    return {
        "external_id": f"{source}-{ext_id}", "source": source, "type": jtype, "title": title,
        "company": _text(company, 80) or "?", "category": cat, "skills": skills,
        "location": loc, "remote_type": "Remote" if remote else "On-site",
        "employment_type": "Internship" if jtype == "INTERNSHIP" else "Full-time",
        "experience_level": "Entry" if jtype == "INTERNSHIP" else "Mid",
        "salary_min": None, "salary_max": None, "salary_currency": "USD",
        "is_verified": verified, "apply_url": url,
        "description": _text(desc, 600) or f"{title} at {company}. Apply on the original listing.",
        "age_days": max(0, (now - posted) / 86400),
        "days_left": max(1, (expires - now) / 86400) if expires else 60,
        "deadline_known": bool(expires),
        "live": True,
    }


# ------------------------------------------------------------------ sources
def _greenhouse(slug: str, name: str):
    d = _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=false", 10)
    out = []
    for j in d.get("jobs", []):
        title = j.get("title") or ""
        loc = (j.get("location") or {}).get("name") or ""
        # keep: tech roles, plus anything tagged intern; and prefer India / remote
        it = _norm("greenhouse:" + slug, j.get("id"), title, name, loc,
                   j.get("absolute_url"), posted=_epoch(j.get("updated_at")), verified=False)
        if it:
            out.append(it)
    return out


def _lever(slug: str, name: str):
    d = _get(f"https://api.lever.co/v0/postings/{slug}?mode=json", 10)
    out = []
    for j in d:
        title = j.get("text") or ""
        cats = j.get("categories") or {}
        loc = cats.get("location") or ""
        it = _norm("lever:" + slug, j.get("id"), title, name, loc, j.get("hostedUrl"),
                   desc=j.get("descriptionPlain") or "", posted=_epoch(j.get("createdAt")),
                   verified=False)
        if it:
            out.append(it)
    return out


def _remotive():
    out = []
    for cat in ("software-dev", "data", "devops"):
        d = _get(f"https://remotive.com/api/remote-jobs?category={cat}&limit=80")
        for j in d.get("jobs", []):
            it = _norm("remotive", j.get("id"), j.get("title"), j.get("company_name"),
                       j.get("candidate_required_location") or "Remote", j.get("url"),
                       desc=j.get("description"), posted=_epoch(j.get("publication_date")),
                       remote=True, extra_skills=[t.lower() for t in (j.get("tags") or [])][:4])
            if it:
                out.append(it)
    return out


def _arbeitnow():
    d = _get("https://www.arbeitnow.com/api/job-board-api")
    out = []
    for j in d.get("data", []):
        title = j.get("title") or ""
        it = _norm("arbeitnow", j.get("slug"), title, j.get("company_name"), j.get("location"),
                   j.get("url"), desc=j.get("description"), posted=_epoch(j.get("created_at")),
                   remote=bool(j.get("remote")), extra_skills=[t.lower() for t in (j.get("tags") or [])][:3])
        if it:
            out.append(it)
    return out


def _remoteok():
    d = _get("https://remoteok.com/api")
    out = []
    for j in d:
        if not isinstance(j, dict) or not j.get("position"):
            continue
        it = _norm("remoteok", j.get("id"), j.get("position"), j.get("company"),
                   j.get("location") or "Remote", j.get("url") or j.get("apply_url"),
                   desc=j.get("description"), posted=_epoch(j.get("date")), remote=True,
                   extra_skills=[t.lower() for t in (j.get("tags") or [])][:4])
        if it:
            out.append(it)
    return out


def _jobicy():
    out = []
    for tag in ("developer", "engineer", "data", "intern"):
        d = _get(f"https://jobicy.com/api/v2/remote-jobs?count=50&tag={tag}")
        for j in d.get("jobs", []):
            it = _norm("jobicy", j.get("id"), j.get("jobTitle"), j.get("companyName"),
                       j.get("jobGeo") or "Remote", j.get("url"),
                       desc=j.get("jobExcerpt") or j.get("jobDescription"),
                       posted=_epoch(j.get("pubDate")), remote=True)
            if it:
                out.append(it)
    return out


def _devpost():
    out = []
    for page in (1, 2):
        d = _get(f"https://devpost.com/api/hackathons?status[]=open&status[]=upcoming&per_page=20&page={page}")
        for h in d.get("hackathons", []):
            loc = (h.get("displayed_location") or {}).get("location") or "Online"
            prize = _text(h.get("prize_amount"), 40)
            it = _norm("devpost", h.get("id"), h.get("title"), h.get("organization_name") or "Devpost",
                       loc, h.get("url"),
                       desc=f"{h.get('submission_period_dates', '')}. Prize pool: {prize}. "
                            f"{h.get('registrations_count', 0)} registered.",
                       jtype="HACKATHON", category="Hackathons",
                       remote=bool(REMOTE.search(loc)) or loc.lower() == "online",
                       extra_skills=[t.get("name", "").lower() for t in (h.get("themes") or [])][:3])
            if it:
                out.append(it)
    return out


def _mlh():
    for season in ("2027", "2026"):
        req = urllib.request.Request(f"https://mlh.io/seasons/{season}/events", headers={"User-Agent": "Mozilla/5.0"})
        page = urllib.request.urlopen(req, timeout=9).read().decode("utf-8", "replace")
        m = re.search(r'application/json">(.*?)</script>', page, re.S)
        if not m:
            continue
        out = []
        for e in json.loads(m.group(1)).get("props", {}).get("upcomingEvents", []):
            loc = e.get("location") or "Online"
            virtual = e.get("isVirtual") or e.get("formatType") == "virtual"
            url = e.get("websiteUrl") or ("https://mlh.io" + (e.get("url") or ""))
            it = _norm("mlh", e.get("slug") or e.get("id"), e.get("name"), "Major League Hacking",
                       loc, url, desc=f"MLH {season} hackathon, {e.get('dateRange')} at {loc}.",
                       posted=_epoch(e.get("startsAt")), jtype="HACKATHON", category="Hackathons",
                       remote=bool(virtual), extra_skills=["hackathon", "students"])
            if it:
                out.append(it)
        if out:
            return out
    return []


def _ashby(slug: str, name: str):
    d = _get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", 10)
    out = []
    for j in d.get("jobs", []):
        it = _norm("ashby:" + slug, j.get("id"), j.get("title"), name,
                   j.get("location") or ("Remote" if j.get("isRemote") else ""), j.get("jobUrl"),
                   desc=j.get("descriptionPlain") or "", posted=_epoch(j.get("publishedAt")),
                   remote=bool(j.get("isRemote")), verified=False)
        if it:
            out.append(it)
    return out


def _unstop_page(kind: str, page: int):
    return _get("https://unstop.com/api/public/opportunity/search-result?opportunity="
                f"{kind}&per_page=30&oppstatus=open&page={page}", 12).get("data", {}).get("data", [])


def _unstop():
    """Unstop: India's student platform. Real deadlines, stipend and eligibility."""
    out = []
    for kind, jtype in (("internships", "INTERNSHIP"), ("hackathons", "HACKATHON")):
        for page in (1, 2, 3, 4):
            try:
                rows = _unstop_page(kind, page)
            except Exception:
                break
            for r in rows:
                jd = r.get("jobDetail") or {}
                locs = jd.get("locations") or []
                loc = ", ".join(locs) if locs else ("Online" if r.get("region") == "online" else r.get("region") or "India")
                if jtype == "INTERNSHIP" and not TECH_TITLE.search(r.get("title") or ""):
                    continue
                if jtype == "INTERNSHIP" and NON_TECH.search(r.get("title") or ""):
                    continue
                it = _norm("unstop", r.get("id"), r.get("title"),
                           (r.get("organisation") or {}).get("name"), loc or "India",
                           "https://unstop.com/" + (r.get("public_url") or ""),
                           desc=_text(r.get("details") or r.get("seo_details") or "", 500),
                           posted=_epoch((r.get("regnRequirements") or {}).get("start_regn_dt")),
                           jtype=jtype, category="Internships" if jtype == "INTERNSHIP" else "Hackathons",
                           remote=(r.get("region") == "online") or jd.get("type") == "wfh",
                           expires=_epoch(r.get("end_date")), verified=False)
                if it:
                    if jd.get("show_salary") and jd.get("max_salary"):
                        it["salary_min"], it["salary_max"] = jd.get("min_salary"), jd.get("max_salary")
                        it["salary_currency"] = "INR"
                    out.append(it)
    return out


def _internshala():
    """Internshala: India internships (CS / data / ML / web)."""
    out = []
    for slug in ("computer-science-internship", "machine-learning-internship",
                 "web-development-internship", "python-django-internship",
                 "artificial-intelligence-ai-internship", "data-science-internship"):
        req = urllib.request.Request(f"https://internshala.com/internships/{slug}/",
                                     headers={"User-Agent": "Mozilla/5.0"})
        try:
            page = urllib.request.urlopen(req, timeout=12).read().decode("utf-8", "replace")
        except Exception:
            continue
        for block in re.split(r'(?=<div[^>]+class="container-fluid individual_internship )', page)[1:]:
            m = re.search(r'class="job-title-href"[^>]*href="([^"]+)"[^>]*>\s*([^<]+)', block)
            if not m:
                continue
            href, title = m.group(1), re.sub(r"\s+", " ", m.group(2)).strip()
            if not re.search(r"intern", title, re.I):
                title += " Internship"
            comp = re.search(r'class="company-name">\s*([^<]+)', block)
            loc = re.search(r'class="row-1-item locations">.*?<a[^>]*>\s*([^<]+)', block, re.S)
            stip = re.search(r"class='stipend'>\s*([^<]+)", block)
            about = re.search(r'class="about_job">.*?class="text">\s*([^<]+)', block, re.S)
            skills = [x.strip().lower() for x in re.findall(r"class='job_skill'>\s*([^<]+)", block)][:6]
            ago = re.search(r"(\d+)\s+(day|week|month)s?\s+ago", block)
            posted = None
            if ago:
                posted = time.time() - int(ago.group(1)) * {"day": 86400, "week": 604800, "month": 2592000}[ago.group(2)]
            elif re.search(r"Just now|Today", block):
                posted = time.time()
            loc_s = loc.group(1).strip() if loc else "India"
            it = _norm("internshala", href.rsplit("/", 1)[-1], title,
                       comp.group(1).strip() if comp else "?", loc_s,
                       "https://internshala.com" + href, jtype="INTERNSHIP", category="Internships",
                       posted=posted, remote=bool(re.search(r"home|remote", loc_s, re.I)),
                       extra_skills=skills,
                       desc=(("Stipend: " + stip.group(1).strip() + ". ") if stip else "")
                            + (about.group(1).strip() if about else ""))
            if it:
                if stip:
                    nums = [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", stip.group(1))]
                    if nums:
                        it["salary_min"], it["salary_max"] = min(nums), max(nums)
                        it["salary_currency"] = "INR"
                out.append(it)
    return out


# ----------------------------------------------------------------- ranking
def relevance(it: dict) -> float:
    """Higher = shown first. Student/early-career + India + company-direct."""
    s = 0.0
    t = it["type"]
    if t == "INTERNSHIP":
        s += 50
    elif t == "HACKATHON":
        s += 30
    if INDIA.search(it["location"]):
        s += 25
    if it["remote_type"] == "Remote":
        s += 8
    if it["is_verified"]:
        s += 10
    if re.search(r"software|\bsde\b|machine learning|\bml\b|\bai\b|\bllm\b|data scien|research|full[- ]?stack|front-?end|backend", it["title"], re.I):
        s += 12
    if any(k in it["skills"] for k in ("python", "react", "javascript", "typescript", "llm", "rag", "genai", "pytorch", "fastapi")):
        s += 6
    if re.search(r"\b(senior|staff|principal|director|head|vp|lead|manager)\b", it["title"], re.I):
        s -= 25
    if re.search(r"\b(sde ?1|sde ?i\b|junior|entry|associate|graduate|new grad)\b", it["title"], re.I):
        s += 15
    s -= min(it["age_days"], 60) * 0.3
    return s


# ---------------------------------------------------------------- aggregate
_CACHE = {"ts": 0.0, "items": [], "sources": {}}
TTL = 3 * 3600
SCHEMA = 3   # bump when the item shape changes: invalidates stale disk caches
_DISK = f"/tmp/mf_live_feed_v{SCHEMA}.json"


def _load_disk():
    try:
        with open(_DISK) as f:
            d = json.load(f)
        if d.get("items"):
            _CACHE.update(ts=float(d["ts"]), items=d["items"], sources=d.get("sources", {}))
    except Exception:
        pass


def _save_disk():
    try:
        with open(_DISK, "w") as f:
            json.dump({"ts": _CACHE["ts"], "items": _CACHE["items"], "sources": _CACHE["sources"]}, f)
    except Exception:
        pass


def fetch_all(force: bool = False, deadline: float = 20.0):
    now = time.time()
    if not _CACHE["items"]:
        _load_disk()
    if not force and _CACHE["items"] and now - _CACHE["ts"] < TTL:
        return _CACHE["items"], _CACHE["sources"]

    tasks = {"remotive": _remotive, "arbeitnow": _arbeitnow, "remoteok": _remoteok,
             "jobicy": _jobicy, "devpost": _devpost, "mlh": _mlh,
             "unstop": _unstop, "internshala": _internshala}
    for slug, name in GREENHOUSE.items():
        tasks[f"greenhouse:{slug}"] = (lambda s=slug, n=name: _greenhouse(s, n))
    for slug, name in LEVER.items():
        tasks[f"lever:{slug}"] = (lambda s=slug, n=name: _lever(s, n))
    for slug, name in ASHBY.items():
        tasks[f"ashby:{slug}"] = (lambda s=slug, n=name: _ashby(s, n))

    items, sources = [], {}
    ex = cf.ThreadPoolExecutor(max_workers=16)
    futs = {ex.submit(fn): name for name, fn in tasks.items()}
    done, _ = cf.wait(list(futs), timeout=deadline)
    for f, name in futs.items():
        if f not in done:
            sources[name] = "timeout"
            continue
        try:
            got = f.result() or []
            items += got
            sources[name] = len(got)
        except Exception as e:  # source down: report, never fabricate
            sources[name] = f"error: {type(e).__name__}"
    ex.shutdown(wait=False, cancel_futures=True)

    seen, uniq = set(), []
    for it in items:
        k = (it["title"].lower(), it["company"].lower(), it["location"].lower())
        if k in seen:
            continue
        seen.add(k)
        uniq.append(it)
    uniq.sort(key=relevance, reverse=True)

    if uniq:
        _CACHE.update({"ts": now, "items": uniq, "sources": sources})
        _save_disk()
    else:  # all failed: keep stale cache, retry soon
        _CACHE["ts"] = now - TTL + 300
        _CACHE["sources"] = sources
    return _CACHE["items"], _CACHE["sources"]
