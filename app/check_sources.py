"""Run live integration checks from a network that permits the selected public sources."""
import argparse,asyncio
import httpx
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:pass
from .sources import SOURCES, UA, Collector, collect_one
from .core import TOPICS
async def run(topic):
    async with httpx.AsyncClient(timeout=httpx.Timeout(9,connect=5),trust_env=False,headers={"User-Agent":UA}) as client:
        c=Collector(client)
        for t in (TOPICS if topic=="all" else [topic]):
            print("\n"+TOPICS[t])
            results=await asyncio.gather(*(collect_one(c,s,t) for s in SOURCES if t in s["topics"]))
            for _,status in results:print(f"{status['state']:8} {status['name']:27} {status['found']:3} · {status['detail']}")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--topic",choices=["all",*TOPICS],default="all");a=p.parse_args();asyncio.run(run(a.topic))
