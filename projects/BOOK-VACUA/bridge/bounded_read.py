"""Bounded, jittered retries for audited READ operations only. Never use for writes."""
import asyncio, math, random
class RetryableReadError(Exception):
    def __init__(self,msg,retry_after=None):super().__init__(msg);self.retry_after=retry_after
class ReadRetriesExhausted(Exception):pass
async def bounded_read(op,attempts=3,budget=20.0,per_try=5.0,base=0.5,cap=2.0,rng=random.uniform,sleep=asyncio.sleep):
    loop=asyncio.get_running_loop();deadline=loop.time()+budget;last=None
    for a in range(1,attempts+1):
        rem=deadline-loop.time()
        if rem<=0:break
        try:
            t=min(per_try,rem)
            async with asyncio.timeout(t):return await op(t)
        except (RetryableReadError,TimeoutError) as e:
            last=e
            if a==attempts:break
            d=rng(0.0,min(cap,base*2**(a-1)));ra=getattr(e,'retry_after',None)
            if ra is not None:
                if not math.isfinite(ra) or ra<0:raise ValueError('invalid Retry-After')
                d=max(d,ra)
            if d>=deadline-loop.time():break
            await sleep(d)
    raise ReadRetriesExhausted('read failed within attempt/time budget') from last
