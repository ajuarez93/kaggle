"""Launch the Name That LLM LoRA training job on SageMaker (boto3, profile `kaggle`, us-east-1).

The installed sagemaker SDK (v3) no longer ships the classic HuggingFace estimator, so the job is created
directly with boto3. Before running: package the code and upload it (done by this script).

Run: AWS_PROFILE=kaggle python3 launch.py [--instance ml.g6e.xlarge] [--max_steps 8000]
v6 classifier (train_cls.py, data from local/prepare_cls_data.py; --upload_data copies local/data_cls to S3 first):
     python3 launch.py --script train_cls.py --upload_data --spot --name ntl-qwen3-8b-cls \
         --model_name Qwen/Qwen3-8B-Base --n_layers 24 --pool_layers 6,12,18,24 --stage1_epochs 1 --stage2_epochs 2 --stage2_lr 5e-5
Logs: aws logs tail /aws/sagemaker/TrainingJobs --log-stream-name-prefix <job> --follow
"""
import argparse, json, os, subprocess, tarfile, time, boto3

HERE = os.path.dirname(os.path.abspath(__file__))
REGION, ACCOUNT = 'us-east-1', '117331419454'
BUCKET = f'kaggle-ajuarez93-{ACCOUNT}'
ROLE = f'arn:aws:iam::{ACCOUNT}:role/KaggleSageMakerExecutionRole'
# Hugging Face PyTorch training DLC (transformers 4.55 supports Qwen3); tag listed with `aws ecr describe-images`
IMAGE = f'763104351884.dkr.ecr.{REGION}.amazonaws.com/huggingface-pytorch-training:2.7.1-transformers4.55.0-gpu-py312-cu128-ubuntu22.04'

ap = argparse.ArgumentParser()
ap.add_argument('--instance', default='ml.g6e.xlarge')
ap.add_argument('--model_name', default='Qwen/Qwen3-4B-Base')
ap.add_argument('--max_steps', type=int, default=8000)
ap.add_argument('--epochs', type=float, default=1.0, help='stage-1 epochs over train.jsonl; 0 skips stage 1 (stage 2 only)')
ap.add_argument('--batch_size', type=int, default=16)
ap.add_argument('--eval_every', type=int, default=1000)
ap.add_argument('--stage2_steps', type=int, default=0, help='extra steps on official.jsonl only, after the pool stage')
ap.add_argument('--stage2_lr', type=float, default=3e-5)
ap.add_argument('--init_adapter', default='', help='S3 prefix of a saved adapter to resume from (becomes channel "adapter")')
ap.add_argument('--max_run', type=int, default=14 * 3600)
ap.add_argument('--name', default='ntl-qwen3-4b-lora')
# v6 classification-head run (sagemaker/train_cls.py)
ap.add_argument('--script', default='train_lora.py', choices=['train_lora.py', 'train_cls.py'])
ap.add_argument('--data_prefix', default='', help='S3 prefix of the train channel (default: ntl-lora/data/ or ntl-lora/cls-data/)')
ap.add_argument('--upload_data', action='store_true', help='train_cls.py: upload local/data_cls/* to the data prefix first')
ap.add_argument('--n_layers', type=int, default=24)
ap.add_argument('--pool_layers', default='6,12,18,24')
ap.add_argument('--lora_r', type=int, default=16)
ap.add_argument('--lr', type=float, default=1e-4)
ap.add_argument('--stage1_epochs', type=float, default=1.0)
ap.add_argument('--stage1_max_steps', type=int, default=0)
ap.add_argument('--stage2_epochs', type=float, default=2.0)
ap.add_argument('--folds', default='0,1,2,3,4,-1')
ap.add_argument('--spot', action='store_true', help='managed spot training with checkpoints in S3 (train_cls.py resumes)')
a = ap.parse_args()
CLS = a.script == 'train_cls.py'
data_prefix = a.data_prefix or ('ntl-lora/cls-data/' if CLS else 'ntl-lora/data/')

sess = boto3.Session(profile_name='kaggle', region_name=REGION)
s3, sm = sess.client('s3'), sess.client('sagemaker')
job = f"{a.name}-{time.strftime('%Y%m%d-%H%M%S')}"

code_key = f'ntl-lora/code/{job}/sourcedir.tar.gz'
tar_path = os.path.join(HERE, 'sourcedir.tar.gz')
with tarfile.open(tar_path, 'w:gz') as t:
    for f in (a.script, 'requirements.txt'):
        t.add(os.path.join(HERE, f), arcname=f)
s3.upload_file(tar_path, BUCKET, code_key); os.remove(tar_path)
if a.upload_data:
    local = os.path.join(HERE, '..', 'local', 'data_cls')
    for f in ('pool.jsonl', 'official.jsonl', 'meta.json'):
        s3.upload_file(os.path.join(local, f), BUCKET, data_prefix + f); print('uploaded', f)

if CLS:
    hp = {'model_name': a.model_name, 'n_layers': a.n_layers, 'pool_layers': a.pool_layers, 'batch_size': a.batch_size,
          'lora_r': a.lora_r, 'lora_alpha': 2 * a.lora_r, 'lr': a.lr, 'stage1_epochs': a.stage1_epochs,
          'stage1_max_steps': a.stage1_max_steps, 'stage2_epochs': a.stage2_epochs, 'stage2_lr': a.stage2_lr, 'folds': a.folds}
else:
    hp = {'model_name': a.model_name, 'epochs': a.epochs, 'batch_size': a.batch_size, 'max_len': 384, 'lr': 1e-4,
          'eval_every': a.eval_every, 'max_steps': a.max_steps, 'stage2_steps': a.stage2_steps, 'stage2_lr': a.stage2_lr}
hp.update({'sagemaker_program': a.script, 'sagemaker_submit_directory': f's3://{BUCKET}/{code_key}',
           'sagemaker_container_log_level': 20, 'sagemaker_region': REGION, 'sagemaker_job_name': job})
extra = {}
if a.spot:
    # managed spot: SageMaker syncs /opt/ml/checkpoints to S3 and restores it after an interruption
    extra = {'EnableManagedSpotTraining': True,
             'CheckpointConfig': {'S3Uri': f's3://{BUCKET}/ntl-lora/checkpoints/{a.name}/', 'LocalPath': '/opt/ml/checkpoints'}}
    stop = {'MaxRuntimeInSeconds': a.max_run, 'MaxWaitTimeInSeconds': a.max_run + 12 * 3600}
else:
    stop = {'MaxRuntimeInSeconds': a.max_run}
sm.create_training_job(
    TrainingJobName=job, RoleArn=ROLE,
    AlgorithmSpecification={'TrainingImage': IMAGE, 'TrainingInputMode': 'File'},
    HyperParameters={k: json.dumps(v) for k, v in hp.items()},
    InputDataConfig=[{'ChannelName': 'train', 'DataSource': {'S3DataSource': {
        'S3DataType': 'S3Prefix', 'S3Uri': f's3://{BUCKET}/{data_prefix}', 'S3DataDistributionType': 'FullyReplicated'}}}]
        + ([{'ChannelName': 'adapter', 'DataSource': {'S3DataSource': {
            'S3DataType': 'S3Prefix', 'S3Uri': a.init_adapter, 'S3DataDistributionType': 'FullyReplicated'}}}] if a.init_adapter else []),
    OutputDataConfig={'S3OutputPath': f's3://{BUCKET}/ntl-lora/output'},
    ResourceConfig={'InstanceType': a.instance, 'InstanceCount': 1, 'VolumeSizeInGB': 100},
    StoppingCondition=stop,
    Environment={'HF_HOME': '/tmp/hf', 'TOKENIZERS_PARALLELISM': 'false'},
    Tags=[{'Key': 'project', 'Value': 'kaggle-name-that-llm'}],
    **extra,
)
print('started job', job)
print(f'logs: aws logs tail /aws/sagemaker/TrainingJobs --log-stream-name-prefix {job} --follow')
