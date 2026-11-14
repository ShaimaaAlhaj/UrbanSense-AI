import urllib.request
import urllib.parse
import json
import pandas as pd

# Verify Twitter oEmbed endpoint
def check_tweet(url):
    endpoint = f"https://publish.twitter.com/oembed?url={urllib.parse.quote(url)}"
    headers = {'User-Agent': 'Mozilla/5.0'}
    try:
        req = urllib.request.Request(endpoint, headers=headers)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            return data.get('author_name')
    except Exception:
        return None

# Load dataset
df = pd.read_csv('real_twitter_complaints_600.csv')
print(f"Loaded {len(df)} Twitter citizen complaints.")
print(df['Road_Issue_Category'].value_counts())

# Check sample seed tweet
sample = df.loc[0, 'Tweet_URL']
print(f"Verifying seed tweet: {sample}")
author = check_tweet(sample)
print(f"Author: {author}")
