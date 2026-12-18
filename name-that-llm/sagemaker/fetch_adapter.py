"""Download a finished SageMaker job's adapter to the external SSD and prepare it as a Kaggle dataset folder.

Run: AWS_PROFILE=kaggle python3 fetch_adapter.py --job ntl-qwen3-4b-lora-20261218-130626 [--out /Volumes/PortableSSD/dev/kaggle-data/adapters/ntl-qwen3-4b-lora-v4-sm]
Then: kaggle datasets create -p <out> (first time) / kaggle datasets version -p <out> -m "<message>" (updates).
"""
import argparse, json, os, tarfile, boto3

ap = argparse.ArgumentParser()
ap.add_argument('--job', required=True)
ap.add_argument('--out', default='/Volumes/PortableSSD/dev/kaggle-data/adapters/ntl-qwen3-4b-lora-v4-sm')
ap.add_argument('--slug', default='ntl-qwen3-4b-lora-v4')
a = ap.parse_args()

sess = boto3.Session(profile_name='kaggle', region_name='us-east-1')
sm, s3 = sess.client('sagemaker'), sess.client('s3')
d = sm.describe_training_job(TrainingJobName=a.job)
print(a.job, d['TrainingJobStatus'], d.get('SecondaryStatus'), 'billable seconds:', d.get('BillableTimeInSeconds'))
uri = d['ModelArtifacts']['S3ModelArtifacts']
bucket, key = uri[5:].split('/', 1)
os.makedirs(a.out, exist_ok=True)
tgz = os.path.join(a.out, 'model.tar.gz')
s3.download_file(bucket, key, tgz)
with tarfile.open(tgz) as t:
    t.extractall(a.out, filter='data')
os.remove(tgz)
json.dump({'title': 'Name That LLM: Qwen3-4B-Base LoRA adapter (v4)', 'id': f'ajuarez93/{a.slug}',
           'licenses': [{'name': 'apache-2.0'}]}, open(os.path.join(a.out, 'dataset-metadata.json'), 'w'), indent=1)
vs = os.path.join(a.out, 'valid_scores.json')
if os.path.exists(vs):
    v = json.load(open(vs))
    print(f"valid balanced accuracy: final {v['balanced_accuracy_final']:.4f}, best checkpoint {v['balanced_accuracy_best']:.4f}")
print('files:', sorted(os.listdir(a.out)))
