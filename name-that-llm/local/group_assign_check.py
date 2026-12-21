"""Prompt-group recovery + one-author-per-prompt assignment on the v6 out-of-fold logits (idea inspired by public NTL notebooks)."""
import json,numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics import adjusted_rand_score as ari, balanced_accuracy_score as ba
A='/Volumes/PortableSSD/dev/kaggle-data/adapters/ntl-qwen3-8b-cls-v6/'
rows=[json.loads(l) for l in open('data_cls/official.jsonl')]
y=np.array([int(r['label']) for r in rows]); pr=np.array([r['prompt_id'] for r in rows]); txt=np.array([r['text'] for r in rows])
o=np.load(A+'oof_logits.npy'); L=o-o.max(1,keepdims=True); L=L-np.log(np.exp(L).sum(1,keepdims=True))
def groups(texts,thr):
    X=TfidfVectorizer(stop_words='english',sublinear_tf=True,min_df=2,max_df=0.3).fit_transform(texts)
    Z=TruncatedSVD(200,random_state=0).fit_transform(X); Z/=np.linalg.norm(Z,axis=1,keepdims=True)
    return AgglomerativeClustering(n_clusters=None,distance_threshold=thr,metric='cosine',linkage='average').fit_predict(Z)
def assign(cl,Lg):
    pred=Lg.argmax(1).copy()
    for c in np.unique(cl):
        idx=np.where(cl==c)[0]
        if len(idx)<2 or len(idx)>18: continue
        r,cc=linear_sum_assignment(-Lg[idx]); pred[idx[r]]=cc
    return pred
rng=np.random.default_rng(0)
for name,sel in (('full 18/prompt',np.arange(len(y))),('8/prompt',np.concatenate([rng.choice(np.where(pr==p)[0],8,replace=False) for p in np.unique(pr)])),('4/prompt',np.concatenate([rng.choice(np.where(pr==p)[0],4,replace=False) for p in np.unique(pr)]))):
    print(name,'n',len(sel),'base BA',round(ba(y[sel],L[sel].argmax(1)),4))
    for thr in (0.5,0.6,0.7,0.8,0.9):
        cl=groups(txt[sel],thr); pred=assign(cl,L[sel])
        print('  thr',thr,'clusters',len(np.unique(cl)),'ARI',round(ari(pr[sel],cl),3),'BA',round(ba(y[sel],pred),4))
