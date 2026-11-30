import gzip, re, sys
data = gzip.open(sys.argv[1]).read().decode("utf-8", "ignore")
ch = sorted(set(re.findall(r'<programme[^>]*channel="([^"]+)"', data)))
print("channels with programmes:", len(ch))
print("programmes:", data.count("<programme"))
print("\n".join(ch))
