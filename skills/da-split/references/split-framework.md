# 实验分组框架

> 本文件为 da-split Skill 的参考文档，供 mainAgent 在执行分组时直接遵循。

## 1. 分组策略选择

### 1.1 决策树

```
样本需要分组？
├─ 有明确的打平维度（如城市、用户等级、历史消费）？
│   ├─ 打平维度 ≤ 5 个，且均为低基数分类（unique ≤ 20）
│   │   └─ 分层随机化（Stratified Randomization）
│   └─ 打平维度 > 5 个，或含连续变量，或含高基数分类（unique > 20）
│       └─ 倾向性评分匹配（PSM）/ 重加权
└─ 无特定打平需求，或样本量 > 100万
    └─ 简单随机化（Simple Randomization）
```

### 1.2 方法对比

| 方法 | 适用场景 | 优点 | 缺点 | 依赖库 |
|------|---------|------|------|--------|
| 简单随机化 | 无打平需求 / 大样本 | 简单快速 | 小样本可能不均衡 | 无（numpy） |
| 分层随机化 | 1-5 个低基数分类维度 | 保证关键维度均衡 | 高基数维度层数爆炸 | 无（numpy+pandas） |
| PSM | 多维度 / 含连续变量 | 精细均衡控制 | 计算开销大，需 sklearn | sklearn |

### 1.3 高基数分类变量处理

某分类维度 unique 值 > 20（如城市 300 个）：
- **聚合为大区**：城市 → 一线/二线/三线/其他
- **改用 PSM**：将高基数变量作为协变量
- **Top-N 分层**：只对 Top-10 分层，其余归为"其他"

## 2. 分组方法实现

### 2.1 简单随机化

```python
import numpy as np

def simple_randomize(df, n_groups=2, ratio=None, seed=42):
    """简单随机分组
    ratio: 各组比例，如 [0.5, 0.5] 或 [0.3, 0.3, 0.4]
    """
    np.random.seed(seed)
    if ratio is None:
        ratio = [1/n_groups] * n_groups
    
    df = df.sample(frac=1, random_state=seed).reset_index(drop=True)
    sizes = [int(len(df) * r) for r in ratio]
    sizes[-1] = len(df) - sum(sizes[:-1])  # 最后一组补足剩余样本
    boundaries = np.cumsum([0] + sizes)
    for i in range(n_groups):
        df.loc[boundaries[i]:boundaries[i+1]-1, 'group'] = f'group_{i}'
    return df
```

### 2.2 分层随机化

```python
def stratified_randomize(df, strata_cols, n_groups=2, ratio=None, seed=42):
    """分层随机化：在每个层内按比例随机分组"""
    np.random.seed(seed)
    if ratio is None:
        ratio = [1/n_groups] * n_groups
    
    result = []
    for _, stratum in df.groupby(strata_cols):
        stratum = stratum.sample(frac=1, random_state=seed).reset_index(drop=True)
        sizes = [int(len(stratum) * r) for r in ratio]
        sizes[-1] = len(stratum) - sum(sizes[:-1])
        boundaries = np.cumsum([0] + sizes)
        for i in range(n_groups):
            stratum.loc[boundaries[i]:boundaries[i+1]-1, 'group'] = f'group_{i}'
        result.append(stratum)
    return pd.concat(result, ignore_index=True)
```

### 2.3 倾向性评分匹配（PSM）

```python
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import NearestNeighbors

def psm_match(df, treatment_col, covariates, caliper=0.05, seed=42):
    """倾向性评分匹配
    treatment_col: 标识处理组的列（0/1）
    covariates: 需要打平的协变量列名列表
    caliper: 匹配卡尺（默认 0.05）
    """
    lr = LogisticRegression(random_state=seed, max_iter=1000)
    lr.fit(df[covariates], df[treatment_col])
    df['propensity_score'] = lr.predict_proba(df[covariates])[:, 1]
    
    treated = df[df[treatment_col] == 1]
    control = df[df[treatment_col] == 0]
    
    nn = NearestNeighbors(n_neighbors=1, metric='euclidean')
    nn.fit(control[['propensity_score']])
    distances, indices = nn.kneighbors(treated[['propensity_score']])
    
    matched_mask = distances.flatten() < caliper
    matched_treated = treated[matched_mask]
    matched_control = control.iloc[indices.flatten()[matched_mask]]
    
    return matched_treated, matched_control, df['propensity_score']
```

## 3. 均衡性检验

### 3.1 检验项目

对每个打平维度：

| 变量类型 | 检验方法 | 合格标准 |
|----------|----------|----------|
| 连续变量 | 标准化均差（SMD）| SMD < 0.1 |
| 连续变量 | t检验 p值 | p > 0.05（辅助参考） |
| 分类变量 | 卡方检验 p值 | p > 0.05 |
| 分类变量 | 各类别占比差 | 差异 < 2个百分点 |

### 3.2 检验实现

```python
def balance_check(df, group_col, check_cols):
    """均衡性检验：对比各组在 check_cols 上的差异"""
    from scipy import stats
    
    results = []
    groups = df[group_col].unique()
    
    for col in check_cols:
        if df[col].dtype in ['float64', 'int64']:
            g0 = df[df[group_col]==groups[0]][col]
            g1 = df[df[group_col]==groups[1]][col]
            smd = abs(g0.mean() - g1.mean()) / np.sqrt((g0.std()**2 + g1.std()**2) / 2)
            _, p_val = stats.ttest_ind(g0, g1)
            status = '✓' if smd < 0.1 else '✗'
            results.append({'变量': col, '类型': '连续', 'SMD': f'{smd:.4f}', 'p值': f'{p_val:.4f}', '状态': status})
        else:
            contingency = pd.crosstab(df[group_col], df[col])
            _, p_val, _, _ = stats.chi2_contingency(contingency)
            status = '✓' if p_val > 0.05 else '✗'
            results.append({'变量': col, '类型': '分类', 'SMD': '-', 'p值': f'{p_val:.4f}', '状态': status})
    
    return pd.DataFrame(results)
```

### 3.3 不均衡处理

若检验不通过（任何维度 SMD ≥ 0.1 或卡方 p < 0.05）：

1. **换随机种子重试**（最多 5 次），寻找更好的分组
2. 若仍不通过 → 在报告中标注不均衡的维度，建议：
   - 增加分层维度（将不均衡的维度加入分层条件）
   - 改用 PSM 方法
   - 接受不均衡但在分析时做协变量调整

## 4. 输出规范

### 4.1 分组结果文件

`processed/group_assignment.csv`：

```csv
user_id,group,propensity_score
1001,experiment,0.52
1002,control,0.48
```

必含列：
- 原始数据中的唯一标识列（如 user_id）
- `group` 列（分组标签：experiment/control，或 group_0/group_1/...）
- `propensity_score` 列（PSM 方法时；随机化方法时为空）

### 4.2 均衡性报告

`processed/balance_check.md`：

```markdown
# 分组均衡性检验报告

## 分组概况
- 分组方法：{方法名}
- 随机种子：{seed}
- 实验组：{n1} 人（{ratio1}%）
- 对照组：{n2} 人（{ratio2}%）

## 均衡性检验

| 变量 | 类型 | 实验组均值/占比 | 对照组均值/占比 | SMD | p值 | 状态 |
|------|------|----------------|----------------|-----|-----|------|
| age | 连续 | 28.3 | 28.1 | 0.032 | 0.72 | ✓ |
| city | 分类 | - | - | - | 0.85 | ✓ |
| level | 分类 | - | - | - | 0.03 | ✗ |

## 结论
{均衡/不均衡的总体判断}
{不均衡时的建议处理方式}
```

### 4.3 Python 脚本

`scripts/split_groups.py`：
- 可独立运行
- 包含分组逻辑 + 均衡性检验 + 结果保存
- 固定随机种子保证可复现
- 脚本头部声明所需库（pandas, numpy, scipy, sklearn）

## 5. 质量标准

- [ ] 随机种子已固定且记录在脚本和报告中
- [ ] 各组样本量符合预设比例（误差 < 1%）
- [ ] 均衡性检验覆盖所有打平维度
- [ ] 均衡性检验结果写入报告
- [ ] 分组结果含唯一标识列，可与原始数据关联

## 6. 禁止事项

- 不删除样本（除非 PSM 卡尺要求）——分组应覆盖全量样本
- 不手动调整分组结果来"改善"均衡性——均衡性靠方法保证，不靠手工
- 不省略均衡性检验——没有检验的分组不可信
- 不使用不固定的随机种子——结果必须可复现
- 不在均衡性不通过时默默继续——必须在报告中明确标注
