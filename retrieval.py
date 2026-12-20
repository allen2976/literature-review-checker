"""Stable ranking only. Never exclude a paper by score."""
import math,re,unicodedata
from collections import Counter

VOCAB = """光学 optics optical
光谱 spectral spectrum spectroscopy
光子 photon photonic
材料 material materials
纳米 nano nanoparticle
激光 laser
吸收 absorption absorb
波长 wavelength
太阳能 solar
电池 battery cell
能量 energy
温度 temperature thermal
热量 heat thermal
磁场 magnetic
传感 sensor sensing
偏振 polarization polarisation
量子 quantum
图像 image imaging
视觉 vision visual
分类 classification classifier
检测 detection detect
预测 prediction predict predictive
学习 learning
深度 deep depth
神经 neural
网络 network
机器 machine
数据 data dataset
算法 algorithm
人工智能 ai intelligence
语言 language
增强 enhancement enhance
性能 performance
准确 accuracy precision
环境 environmental environment
污染 pollution contamination
水质 water quality
颗粒 particle particulate
塑料 plastic microplastic
废水 wastewater
生态 ecosystem ecological
土壤 soil
气候 climate
碳 carbon
农业 agriculture agricultural
植物 plant
生长 growth
生物 biomass biological
细菌 bacterial bacteria
微生物 microbial microbiome
蛋白 protein
营养 nutrition nutritional nutrient
食品 food
浓度 concentration
含量 content
产量 yield
鱼 fish
海洋 marine ocean
森林 forest
降水 rainfall precipitation
教育 education educational
教学 teaching
学生 student
经济 economic economy
风险 risk
治疗 treatment therapy
健康 health
临床 clinical
患者 patient
疾病 disease
诊断 diagnosis diagnostic
基因 gene genetic
癌 cancer
药物 drug
随机 randomized random
儿童 children pediatric"""
STOP=set('the and for with that are what how does this can from between using study was which have result into more than'.split())
def terms(s):
    s=unicodedata.normalize('NFKC',s or '').lower()
    return {w[:-1] if len(w)>4 and w.endswith('s') and not w.endswith(('ss','is','us')) else w
            for w in re.findall(r'[a-z][a-z0-9]{1,}',s)}-STOP

def rank(question,records):
    groups=[{w} for w in sorted(terms(question))]
    groups.extend(terms(line) for line in VOCAB.splitlines() if line.split()[0] in question)
    fields=[(terms(r.get('title')),terms(r.get('abstract'))) for r in records]
    df=Counter(w for t,a in fields for w in t|a)
    def score(pair):
        t,a=pair
        return sum(max((math.log1p(len(fields)/df[w])*(2 if w in t else 1)
                        for w in g & (t|a)),default=0) for g in groups)
    return [records[i] for i in sorted(range(len(records)),key=lambda i:-score(fields[i]))]

def display(records,question,field):
    ids={id(r):k for k,r in records.items()}
    if field=='title':
        order=rank(question,[dict(title=r['title'],key=k) for k,r in records.items()])
        return [r['key'] for r in order]
    return [ids[id(r)] for r in rank(question,list(records.values()))]
