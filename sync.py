#!/usr/bin/env python3
"""Mirror upstream JinSB metadata in German; never execute downloaded code."""
from __future__ import annotations
import argparse, copy, hashlib, json, os, re, sys, tempfile, time
from collections import defaultdict
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

SOURCE = "https://raze-ux.github.io/jinsb_repo/repo.json"
ROOT = Path(__file__).resolve().parent
LIMIT = 25 * 1024 * 1024
SECTIONS = {
    "Apps":"Apps", "Cask 3 (Apps)":"Cask 3 (Apps)", "Dynamic Island":"Dynamic Island",
    "Status Bar":"Statusleiste", "Home Screen":"Home-Bildschirm", "Lock Screen":"Sperrbildschirm",
    "Dock":"Dock", "Control Center":"Kontrollzentrum", "Gestures":"Gesten",
    "Multitasking":"Multitasking", "App Switcher":"App-Umschalter", "Themes / UI":"Designs & Oberfläche",
    "Privacy":"Datenschutz", "Entertainment":"Unterhaltung", "Home Bar":"Home-Leiste",
    "System":"System", "Notifications":"Mitteilungen", "Utilities":"Werkzeuge",
    "Buttons":"Tasten", "Clock":"Uhr", "Camera Control":"Kamerasteuerung", "App Library":"App-Mediathek",
    "Island":"Dynamic Island", " 🎉 Bonne année 2027 🎉":"🎉 Frohes neues Jahr 2027 🎉",
}
FIELDS = {"title", "subtitle", "description", "placeholder", "label", "footer", "message", "hint"}
LANGS = {"af","ar","ast","az","ba","be","bg","bn","br","bs","ca","ceb","cs","cy","da","de","el","en","es","et","fa","ff","fi","fr","fy","ga","gd","gl","gu","ha","he","hi","hr","ht","hu","hy","id","ig","ilo","is","it","ja","jv","ka","kk","km","kn","ko","lb","lg","ln","lo","lt","lv","mg","mk","ml","mn","mr","ms","my","ne","nl","no","ns","oc","or","pa","pl","ps","pt","ro","ru","sd","si","sk","sl","so","sq","sr","ss","su","sv","sw","ta","th","tl","tn","tr","uk","ur","uz","vi","wo","xh","yi","yo","zh","zu"}
def read_json(path, default=None):
    if not path.exists(): return default
    return json.loads(path.read_text(encoding="utf-8"))
def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == data: return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        f.write(data); tmp = Path(f.name)
    tmp.replace(path)
    
def fetch_source(url):
    for attempt in range(3):
        try:
            req = Request(url, headers={
                "User-Agent": "JinSB-DE/1.0"
            })
            with urlopen(req, timeout=60) as response:
                if urlsplit(response.geturl()).scheme != "https":
                    raise ValueError("Unsafe redirect")
                data = response.read(LIMIT + 1)

            if len(data) > LIMIT:
                raise ValueError("Source too large")

            return json.loads(data)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def absolute_url(value, base=SOURCE):
    resolved = urljoin(base, value)
    u = urlsplit(resolved)
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        raise ValueError("Unsupported URL: " + str(value))
    return resolved
    
def get_source():
    sources = read_json(ROOT / "sources.json")
    merged = None
    seen = set()

    for source in sources:
        url = absolute_url(source["url"])
        excluded = set(source.get("exclude_ids", []))
        data = fetch_source(url)
        packages = validate(data)

        if merged is None:
            merged = copy.deepcopy(data)
            merged["packages"] = []

        for package in packages:
            if package["id"] in seen or package["id"] in excluded:
                continue

            for key in ("file", "icon"):
                if package.get(key) and not package[key].startswith("data:"):
                    package[key] = absolute_url(package[key], url)

            merged["packages"].append(package)
            seen.add(package["id"])

    return merged

def validate(source, old_count=0, allow_drop=False):
    if not isinstance(source, dict) or not isinstance(source.get("packages"),list):
        raise ValueError("Invalid source structure")
    packages=source["packages"]
    if not packages or (old_count and len(packages)<old_count*0.8 and not allow_drop):
        raise ValueError("Unexpected source size; last valid mirror remains unchanged")
    ids=set()
    for p in packages:
        if not isinstance(p,dict) or not all(isinstance(p.get(k),str) and p[k].strip() for k in ("id","name","version")):
            raise ValueError("Invalid package metadata")
        if p["id"] in ids: raise ValueError("Duplicate ID: "+p["id"])
        ids.add(p["id"])
        if p.get("file"):
            absolute_url(p["file"])
            if not isinstance(p.get("sha256"),str) or not re.fullmatch(r"[a-fA-F0-9]{64}",p["sha256"]):
                raise ValueError("Missing or invalid checksum: "+p["id"])
        elif not isinstance(p.get("script"),str) or not p["script"].strip():
            raise ValueError("Package has neither file nor script: "+p["id"])
    return packages
def clean_description(s):
    # The upstream publishes English followed by a Russian translation.
    # Split only when the second half starts with Cyrillic.
    return re.split(r"\s+/\s+(?=[\u0400-\u04ff])",s,maxsplit=1)[0].strip()
def name_parts(s):
    lines=[x.strip() for x in s.splitlines() if x.strip()]
    if len(lines)>1:
        # Keep the canonical Latin-script product name, translate the localized label.
        canonical=lines[-1].split(" · ",1)[0].strip()
        if canonical: return canonical, lines[0]
    return s.strip(), None
def nice_name(s, translate):
    canonical, localized=name_parts(s)
    phrases = {"No Ads":"Ohne Werbung","No ads":"Ohne Werbung","(Settings)":"(Einstellungen)",
               "No Jailbreak":"Ohne Jailbreak","Battery Bar":"Batterieleiste"}
    for a,b in phrases.items(): canonical=canonical.replace(a,b)
    # Product names are identifiers for users: retain them, add the translated label where present.
    if localized and localized.casefold()!=canonical.casefold():
        label=translate(localized).strip()
        if label and label.casefold()!=canonical.casefold(): return canonical+" – "+label
    return canonical
def iter_pref_strings(obj):
    if isinstance(obj, list):
        for v in obj: yield from iter_pref_strings(v)
    elif isinstance(obj, dict):
        for k,v in obj.items():
            if k in FIELDS and isinstance(v,str) and v.strip(): yield obj,k,v
            elif k in {"prefs","children","items","groups","sections"} and isinstance(v,(list,dict)):
                yield from iter_pref_strings(v)
            # Do NOT translate key, option values, default or script: these may be compared by code.
def required_strings(packages):
    strings=[]
    for p in packages:
        canonical,localized=name_parts(p["name"])
        if localized and localized.casefold()!=canonical.casefold(): strings.append(localized)
        if isinstance(p.get("description"),str) and p["description"].strip(): strings.append(clean_description(p["description"]))
        if isinstance(p.get("section"),str) and p["section"] not in SECTIONS: strings.append(p["section"])
        for _,_,s in iter_pref_strings(p.get("prefs",[])): strings.append(s)
    return list(dict.fromkeys(x for x in strings if x.strip()))
# ---- Handgeschriebene deutsche Texte (uebersetzungen.json) ----
# pakete:  Name und Beschreibung je Paket-ID
# texte:   Originaltext -> deutscher Text, gilt vor der maschinellen Uebersetzung
# auswahl: Auswahloptionen je Paket-ID, "*" gilt fuer alle eingebetteten Pakete
# skript:  einzelne Textstellen im Skript, [alt, neu]; nur wenn sie genau einmal vorkommen
MANUAL = read_json(ROOT / "uebersetzungen.json", {}) or {}

def choice_maps(package, manual):
    """Je Auswahlfeld {Original: Deutsch}. Ein Feld mit mehrdeutigen Texten bleibt im Original."""
    words = {**manual.get("auswahl", {}).get("*", {}), **manual.get("auswahl", {}).get(package["id"], {})}
    maps = {}
    for row in package.get("prefs", []):
        options = row.get("options") if isinstance(row, dict) else None
        if row.get("kind") != "choice" or not row.get("key") or not isinstance(options, list):
            continue
        if not all(isinstance(o, str) for o in options):
            continue
        german = [words.get(o, o) for o in options]
        if german == options:
            continue
        if len(set(german)) != len(options) or any(g != o and g in options for g, o in zip(german, options)):
            print(f"Auswahl bleibt im Original: {package['id']} / {row['key']}")
            continue
        maps[row["key"]] = {o: g for o, g in zip(options, german) if o != g}
    return maps

def localize_choices(package, manual):
    """Uebersetzt Auswahltexte. Das Skript bekommt ueber pref() weiterhin die Originalwerte."""
    script = package.get("script")
    if not isinstance(script, str) or re.search(r"\bsetPref\s*\(", script):
        return
    maps = choice_maps(package, manual)
    if not maps:
        return
    for row in package["prefs"]:
        words = maps.get(row.get("key")) if isinstance(row, dict) else None
        if words:
            row["options"] = [words.get(o, o) for o in row["options"]]
            if row.get("default") in words:
                row["default"] = words[row["default"]]
    back = json.dumps({k: {g: o for o, g in w.items()} for k, w in maps.items()}, ensure_ascii=False)
    package["script"] = ("// Deutsche Auswahltexte zurueck auf die Originalwerte; alte Werte bleiben gueltig.\n"
        "try{var __deO=pref,__deM=" + back + ";pref=function(k){var v=__deO(k),m=__deM[k];"
        "return m&&Object.prototype.hasOwnProperty.call(m,v)?m[v]:v;};}catch(e){}\n" + script)

def apply_manual(result, manual=None):
    manual = MANUAL if manual is None else manual
    for p in result["packages"]:
        own = manual.get("pakete", {}).get(p["id"], {})
        if own.get("name"): p["name"] = own["name"]
        if own.get("beschreibung"): p["description"] = own["beschreibung"]
        for old, new in manual.get("skript", {}).get(p["id"], []):
            if isinstance(p.get("script"), str) and p["script"].count(old) == 1:
                p["script"] = p["script"].replace(old, new)
        localize_choices(p, manual)
    return result

class Translator:
    def __init__(self,cache):
        self.cache=cache
    @staticmethod
    def key(s): return hashlib.sha256(("m2m100-de-v1\0"+s).encode()).hexdigest()
    def __call__(self,s):
        if not s.strip(): return s
        if s in MANUAL.get("texte", {}): return MANUAL["texte"][s]
        return self.cache[self.key(s)]
    def fill(self,texts):
        todo=[s for s in texts if s not in MANUAL.get("texte",{}) and self.key(s) not in self.cache]
        if not todo: print("No new translations."); return
        from langdetect import detect, DetectorFactory
        import torch
        from transformers import M2M100ForConditionalGeneration, M2M100Tokenizer
        DetectorFactory.seed=0
        torch.set_num_threads(min(4,os.cpu_count() or 2))
        grouped=defaultdict(list)
        for s in todo:
            try: lang=detect(s)
            except Exception: lang="en"
            lang={"zh-cn":"zh","zh-tw":"zh","no":"no"}.get(lang,lang)
            if lang not in LANGS: lang="en"
            if lang=="de": self.cache[self.key(s)]=s
            else: grouped[lang].append(s)
        if not grouped: return
        model_name="facebook/m2m100_418M"
        tokenizer=M2M100Tokenizer.from_pretrained(model_name)
        model=M2M100ForConditionalGeneration.from_pretrained(model_name,trust_remote_code=False).eval()
        done=0
        for lang,values in grouped.items():
            tokenizer.src_lang=lang
            for i in range(0,len(values),8):
                batch=values[i:i+8]
                # Split long descriptions instead of silently truncating.
                chunks=[]; counts=[]
                for s in batch:
                    tokens=tokenizer.encode(s,add_special_tokens=False)
                    parts=[tokenizer.decode(tokens[j:j+400],skip_special_tokens=True) for j in range(0,len(tokens),400)] or [s]
                    chunks.extend(parts);counts.append(len(parts))
                out=[]
                for j in range(0,len(chunks),8):
                    enc=tokenizer(chunks[j:j+8],return_tensors="pt",padding=True,truncation=False)
                    with torch.inference_mode():
                        gen=model.generate(**enc,forced_bos_token_id=tokenizer.get_lang_id("de"),max_new_tokens=530,num_beams=2)
                    out.extend(tokenizer.batch_decode(gen,skip_special_tokens=True))
                cursor=0
                for s,count in zip(batch,counts):
                    result=" ".join(out[cursor:cursor+count]).strip();cursor+=count
                    if not result: raise ValueError("Empty translation")
                    self.cache[self.key(s)]=result
                done+=len(batch);print(f"Translated {done}/{len(todo)}",flush=True)
def build(source, translate, old_count=0, allow_drop=False):
    packages=validate(source,old_count,allow_drop)
    result=copy.deepcopy(source)
    result["name"]="JinSB – Deutsch"
    result["description"]="Deutschsprachiger Spiegel des Raze-UX-Sammelrepositories. Originalpakete und Autoren bleiben unverändert."
    for p in result["packages"]:
        p["name"]=nice_name(p["name"],translate)
        if isinstance(p.get("description"),str): p["description"]=translate(clean_description(p["description"]))
        if isinstance(p.get("section"),str):
            p["section"]=SECTIONS[p["section"]] if p["section"] in SECTIONS else translate(p["section"])
        for obj,k,s in iter_pref_strings(p.get("prefs",[])): obj[k]=translate(s)
        for k in ("file","icon"):
            if isinstance(p.get(k),str) and p[k] and not p[k].startswith("data:"):
                p[k]=absolute_url(p[k])
    for k in ("icon",):
        if isinstance(result.get(k),str) and result[k] and not result[k].startswith("data:"):
            result[k]=absolute_url(result[k])
    # Verify installation-critical fields remained equal; only relative URLs may be resolved.
    for a,b in zip(packages,result["packages"]):
        for key in ("id","version","author","script","sha256","app","only"):
            if a.get(key)!=b.get(key): raise ValueError("Changed protected field: "+key)
        if a.get("file") and absolute_url(a["file"])!=b.get("file"): raise ValueError("Changed package URL")
    return result
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source-file",type=Path,help="Local test input, not used by automation")
    parser.add_argument("--allow-drop",action="store_true",help="Permit large intentional removals")
    args=parser.parse_args()
    source=read_json(args.source_file) if args.source_file else get_source()
    out=ROOT/"public/repo.json"; cache_path=ROOT/"translations.json"
    old=read_json(out,{})
    packages=validate(source,len(old.get("packages",[])),args.allow_drop)
    cache=read_json(cache_path,{})
    tr=Translator(cache)
    tr.fill(required_strings(packages))
    result=build(source,tr,len(old.get("packages",[])),args.allow_drop)
    apply_manual(result)
    write_json(cache_path,cache)
    write_json(out,result)
    print(f"Generated {len(packages)} entries; {len(cache)} cached translations.")
if __name__=="__main__": main()
