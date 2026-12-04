"""Deterministic lexical retrieval and structural checks, no answer-generation claim."""
import collections, hashlib, json, math, re, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
out=Path(sys.argv[1]); out.mkdir(parents=True,exist_ok=True)
DOC=ROOT/"docs/rag"
HEAD=re.compile(r"^## ([A-Z][A-Z0-9-]*-\d{3})\s+[—–-]\s+(.+)$",re.M)
classes=re.compile(r"\b(?:PHYSICAL-(?:REPORTED|REPRODUCED|UNVERIFIED-CAPTURE)|HOST-(?:REPORTED|REPRODUCED)|BUILD-(?:REPORTED|REPRODUCED)|DOCUMENTED|DERIVED|PROPOSED|NOT-RUN|FAILED|INCONCLUSIVE)\b")
chunks={}
for f in sorted(DOC.glob("*.md")):
    t=f.read_text(encoding="utf-8"); matches=list(HEAD.finditer(t))
    for i,m in enumerate(matches):
        id,title=m.groups()
        assert id not in chunks,("duplicate claim",id)
        end=matches[i+1].start() if i+1<len(matches) else len(t)
        body=t[m.end():end].strip()
        assert body,("empty claim",id)
        chunks[id]={"id":id,"title":title,"document":f.relative_to(ROOT).as_posix(),
                    "body":body,"document_sha256":hashlib.sha256(f.read_bytes()).hexdigest(),
                    "evidence_classes":sorted(set(classes.findall(body))),"source_urls":sorted(set(re.findall(r"https?://[^\s)\]>]+",body))),
                    "document_provenance_urls":sorted(set(re.findall(r"https?://[^\s)\]>]+",t)))}
orig=json.loads((ROOT/"research/rag-compute-001/claims.json").read_text(encoding="utf-8"))
for c in orig["claims"]:
    assert c["id"] in chunks and c["document"]==chunks[c["id"]]["document"]
    assert c.get("status") and c.get("limitation")
    assert all((ROOT/p).is_file() for p in c["result"])
    chunks[c["id"]]["indexed_evidence_class"]=c["status"]
    chunks[c["id"]]["limitation"]=c["limitation"]
    chunks[c["id"]]["result"]=c["result"]
    chunks[c["id"]]["reference_revisions"]=orig["reference_revisions"]
# Fail broken relative file links in RAG documents; heading anchors and external URL validity
# are deliberately not certified by this checker. Index must link every corpus document.
links=[]; broken=[]
for f in sorted(DOC.glob("*.md")):
    for target in re.findall(r"\]\(([^)\s]+)\)",f.read_text(encoding="utf-8")):
        if "://" in target or target.startswith(("#","mailto:")): continue
        path=target.split("#",1)[0]
        if path and not (f.parent/path).exists(): broken.append([f.name,target])
        links.append([f.name,target])
index=(DOC/"README.md").read_text(encoding="utf-8")
unindexed=[f.name for f in DOC.glob("*.md") if f.name!="README.md" and f.name not in index]
assert not broken,("broken file links",broken)
assert not unindexed,("unindexed documents",unindexed)
questions=[]
for path in (ROOT/"research/rag-compute-001/retrieval-questions.json",Path(__file__).with_name("questions.json")):
    questions+=json.loads(path.read_text(encoding="utf-8"))["questions"]
assert len({q["id"] for q in questions})==len(questions)
assert all(q["expected"] and all(i in chunks for i in q["claims"]) for q in questions)
STOP=set("a an the of in on for to is are does do can and or with that this it from be by as at not no".split())
def tokens(s):
    return [x for x in re.findall(r"[a-z0-9]+",s.lower()) if x not in STOP]
def counts(s): return collections.Counter(tokens(s))
vectors={i:counts((c["title"]+" ")*3+c["body"]) for i,c in chunks.items()}
df=collections.Counter(w for v in vectors.values() for w in v)
avg=sum(sum(v.values()) for v in vectors.values())/len(vectors)
def score(q,v):
    length=sum(v.values())
    return sum(math.log(1+(len(vectors)-df[w]+.5)/(df[w]+.5))*v[w]*2.2/(v[w]+1.2*(.25+.75*length/avg)) for w in set(tokens(q)) if v[w])
report=[]
for q in questions:
    ranked=sorted(chunks,key=lambda i:(-score(q["question"],vectors[i]),i))
    pos={i:ranked.index(i)+1 for i in q["claims"]}
    report.append(dict(id=q["id"],question=q["question"],expected=q["expected"],required=q["claims"],rank=pos,
                       retrieved_top12=ranked[:12],all_top12=max(pos.values())<=12,all_top5=max(pos.values())<=5))
summary=dict(structural="PASS",claims=len(chunks),original_index=len(orig["claims"]),questions=len(report),
             relative_file_links=len(links),all_required_top12=sum(r["all_top12"] for r in report),
             all_required_top5=sum(r["all_top5"] for r in report),
             missing_class=[i for i,c in chunks.items() if not c["evidence_classes"]],
             misses_top12=[dict(id=r["id"],rank=r["rank"]) for r in report if not r["all_top12"]],
             limitations="Deterministic lexical BM25-like ranking; expected answers and labels never enter scoring. Retrieval coverage is not answer correctness, semantic entailment, external provenance or all-claim unit validation. Misses retained; no independent LLM answer generation.")
(out/"claim-index.json").write_text(json.dumps({"schema":"rag-convergence/index-v1","claims":list(chunks.values())},indent=2)+"\n")
(out/"retrieval-receipt.json").write_text(json.dumps({"summary":summary,"results":report},indent=2)+"\n")
print(json.dumps(summary,indent=2))
