"""Private JSON-lines bridge for an AI assistant with its own web search tools.

The assistant answers one request at a time. No web, model or mailbox credentials
enter this process. Assistant-supplied page extracts can only create research leads.
"""
import argparse
import html
import json
import os
import sys
from pathlib import Path

from .canon import canonical_domain
from .directed_research import run
from .fetch import FetchResult


def request(kind, **payload):
    print(json.dumps(dict(request=kind,**payload)),flush=True)
    line = sys.stdin.readline(200001)
    if not line or len(line)>200000:
        raise ValueError("missing or excessive response")
    obj = json.loads(line)
    if not isinstance(obj,dict):
        raise ValueError("expected an object")
    return obj


class Session:
    def __init__(self, exchange=request):
        self.exchange = exchange
        self.sources = {}
        self.queries = []

    def __call__(self, task, state, options):
        return self.exchange("choose",task=task,observations=state,options=options).get("index")

    def search(self, query):
        reply = self.exchange("search",query=query,
                              instructions="Search the web. You can refine the query. Return the actual phrase "
                              "and ranked public results with url, title and content. No private identifiers.")
        hits = reply.get("results")
        phrase = reply.get("phrase",query)
        if not isinstance(hits,list) or not isinstance(phrase,str) or len(phrase)>240:
            raise ValueError("invalid search response")
        self.queries.append(dict(proposed=query,actual=phrase))
        return hits[:30]

    def fetch(self,url):
        reply = self.exchange("open",url=url,
                              instructions="Open this exact page. Return source, crawl age, verbatim text blocks "
                              "and same-site links, or an empty object if unavailable. Never use snippets here.")
        if not reply:
            return FetchResult(url,error="unavailable")
        source, blocks, links = reply.get("source"), reply.get("blocks"), reply.get("links",[])
        if (reply.get("url") != url or not isinstance(source,str) or not source.strip()
                or not isinstance(blocks,list) or not blocks or not all(isinstance(b,str) for b in blocks)
                or not isinstance(links,list) or not all(isinstance(link,str) for link in links)):
            raise ValueError("invalid page response")
        self.sources[url] = dict(source=source, crawl=reply.get("crawl","unknown"))
        # Preserve literal text. No supplied HTML, scripts or fabricated markup are interpreted.
        body = "".join("<p>"+html.escape(b)+"</p>" for b in blocks[:150])
        body += "<nav>"+"".join('<a href="'+html.escape(u)+'">Details</a>' for u in links[:60])+"</nav>"
        return FetchResult(url,text=body,status=200,fetched_at="assisted_extract")

    def research(self, excluded, rounds, limit, pages):
        report = run(self,self,self.search,excluded,rounds=rounds,limit=limit,pages=pages,
                     sleep=lambda _:None)
        report.update(mode="assisted_extracts",sources=self.sources,searches=self.queries)
        for row in report["results"]:
            if row["status"]=="research_only":
                row.update(status="needs_live_check", leaders=[], role_inbox=None)
                row["commercial"]["priority"] = "hold"
                row["missing"] = sorted(set(row["missing"]) |
                                        {"live_check","decision_maker","direct_published_route"})
        from collections import Counter
        report["summary"]["outcomes"] = dict(Counter(row["status"] for row in report["results"]))
        report["summary"]["priorities"] = dict(Counter(row["commercial"]["priority"]
                                                    for row in report["results"] if "commercial" in row))
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--exclude",type=Path)
    parser.add_argument("--rounds",type=int,default=4)
    parser.add_argument("--limit",type=int,default=4)
    parser.add_argument("--pages",type=int,default=3)
    args = parser.parse_args()
    if args.out.exists() or not (1<=args.rounds<=12 and 1<=args.limit<=12 and 1<=args.pages<=5):
        parser.error("use new output, 1–12 rounds and domains, 1–5 pages")
    os.umask(0o077)
    excluded = set()
    if args.exclude:
        excluded = {canonical_domain(x.strip()) for x in args.exclude.read_text().splitlines() if x.strip()}
        if None in excluded:
            parser.error("invalid exclusion")
    report = Session().research(excluded,args.rounds,args.limit,args.pages)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf-8") as out:
        json.dump(report,out,indent=2)
    print(json.dumps(dict(complete=True,summary=report["summary"])),flush=True)


if __name__ == "__main__":
    main()
