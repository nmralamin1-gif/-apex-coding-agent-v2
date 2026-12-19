"""Small local benchmark primitives; no network or model calls."""
import statistics,time

def benchmark_callable(fn, iterations=10):
    iterations=max(1,min(int(iterations),1000)); samples=[]
    for _ in range(iterations):
        start=time.perf_counter(); fn(); samples.append((time.perf_counter()-start)*1000)
    ordered=sorted(samples)
    return {'iterations':iterations,'mean_ms':round(statistics.mean(samples),3),'median_ms':round(statistics.median(samples),3),'p95_ms':round(ordered[min(len(ordered)-1,int(len(ordered)*.95))],3),'min_ms':round(min(samples),3),'max_ms':round(max(samples),3)}
