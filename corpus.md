# Corpus

30 formula- and table-rich arXiv papers. The PDFs themselves are **not committed**
(`corpus/*.pdf` is gitignored, ~76 MB); download them from arXiv to reproduce.

Every paper below is referenced by at least one golden-set question, and all 180
questions in `data/draft_questions.json` point into these 30 papers.

| # | arXiv ID | Title |
|---|----------|-------|
| 1 | [1312.5602v1](https://arxiv.org/abs/1312.5602v1) | Playing Atari with Deep Reinforcement Learning |
| 2 | [1312.6114](https://arxiv.org/abs/1312.6114) | Auto-Encoding Variational Bayes |
| 3 | [1406.2661](https://arxiv.org/abs/1406.2661) | Generative Adversarial Nets |
| 4 | [1412.6980](https://arxiv.org/abs/1412.6980) | Adam: A Method for Stochastic Optimization |
| 5 | [1502.03167v3](https://arxiv.org/abs/1502.03167v3) | Batch Normalization: Accelerating Deep Network Training by Reducing Internal Covariate Shift |
| 6 | [1506.01230v2](https://arxiv.org/abs/1506.01230v2) | Stability of Solutions to Stochastic Partial Differential Equations |
| 7 | [1512.00242v1](https://arxiv.org/abs/1512.00242v1) | Towards Dropout Training for Convolutional Neural Networks |
| 8 | [1512.03385](https://arxiv.org/abs/1512.03385) | Deep Residual Learning for Image Recognition |
| 9 | [1706.03762](https://arxiv.org/abs/1706.03762) | Attention Is All You Need |
| 10 | [1803.05649v2](https://arxiv.org/abs/1803.05649v2) | Sylvester Normalizing Flows for Variational Inference |
| 11 | [1805.08672v4](https://arxiv.org/abs/1805.08672v4) | Information Constraints on Auto-Encoding Variational Bayes |
| 12 | [1808.04096v1](https://arxiv.org/abs/1808.04096v1) | Directed Policy Gradient for Safe Reinforcement Learning with Human Advice |
| 13 | [1810.04805](https://arxiv.org/abs/1810.04805) | BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding |
| 14 | [1810.05633v2](https://arxiv.org/abs/1810.05633v2) | Stochastic (Approximate) Proximal Point Methods: Convergence, Optimality, and Adaptivity |
| 15 | [1904.01500v1](https://arxiv.org/abs/1904.01500v1) | Neural Vector Conceptualization for Word Vector Space Interpretation |
| 16 | [2008.06239v2](https://arxiv.org/abs/2008.06239v2) | Language Models as Few-Shot Learner for Task-Oriented Dialogue Systems |
| 17 | [2009.08438v2](https://arxiv.org/abs/2009.08438v2) | Competitiveness of MAP-Elites against Proximal Policy Optimization on Locomotion Tasks in Deterministic Simulations |
| 18 | [2012.04128v1](https://arxiv.org/abs/2012.04128v1) | Direct Numerical Simulation of the Moist Stably Stratified Surface Layer: Turbulence and Fog Formation |
| 19 | [2103.10093v1](https://arxiv.org/abs/2103.10093v1) | Conjectures on Convergence and Scalar Curvature |
| 20 | [2104.09630v2](https://arxiv.org/abs/2104.09630v2) | Quaternion Generative Adversarial Networks |
| 21 | [2105.02723v1](https://arxiv.org/abs/2105.02723v1) | Do You Even Need Attention? A Stack of Feed-Forward Layers Does Surprisingly Well on ImageNet |
| 22 | [2106.06828v1](https://arxiv.org/abs/2106.06828v1) | A Game-Theoretic Approach to Multi-Agent Trust Region Optimization |
| 23 | [2106.08254v2](https://arxiv.org/abs/2106.08254v2) | BEiT: BERT Pre-Training of Image Transformers |
| 24 | [2107.01343v1](https://arxiv.org/abs/2107.01343v1) | Short-term Probabilistic Photovoltaic Power Forecast Based on Deep Convolutional Long Short-term Memory Network and Kernel Density Estimation |
| 25 | [2305.15349v4](https://arxiv.org/abs/2305.15349v4) | On the Convergence of Black-Box Variational Inference |
| 26 | [2306.04338v1](https://arxiv.org/abs/2306.04338v1) | Changing Data Sources in the Age of Machine Learning for Official Statistics |
| 27 | [2306.11113v2](https://arxiv.org/abs/2306.11113v2) | Learn to Accumulate Evidence from All Training Samples: Theory and Practice |
| 28 | [2307.07605v1](https://arxiv.org/abs/2307.07605v1) | First-order Methods for Affinely Constrained Composite Non-convex Non-smooth Problems: Lower Complexity Bound and Near-optimal Methods |
| 29 | [2402.14810v1](https://arxiv.org/abs/2402.14810v1) | GeneOH Diffusion: Towards Generalizable Hand-Object Interaction Denoising via Denoising Diffusion |
| 30 | [2404.02106v1](https://arxiv.org/abs/2404.02106v1) | Neural Ordinary Differential Equation based Sequential Image Registration for Dynamic Characterization |

## Composition

Deliberately mixed so the corpus is not purely deep-learning text: 20 ML/CV/NLP
papers, plus optimization theory (14, 28), stochastic PDEs (6), differential
geometry (19), fluid dynamics (18), and official statistics (26). Formula density
and notation style vary widely across these, which is what makes extraction quality
— rather than retrieval tuning — the binding constraint.

## Downloading

```bash
mkdir -p corpus
while read -r id; do
  curl -L -o "corpus/${id}.pdf" "https://arxiv.org/pdf/${id}"
done <<'IDS'
1312.5602v1
1312.6114
1406.2661
1412.6980
1502.03167v3
1506.01230v2
1512.00242v1
1512.03385
1706.03762
1803.05649v2
1805.08672v4
1808.04096v1
1810.04805
1810.05633v2
1904.01500v1
2008.06239v2
2009.08438v2
2012.04128v1
2103.10093v1
2104.09630v2
2105.02723v1
2106.06828v1
2106.08254v2
2107.01343v1
2305.15349v4
2306.04338v1
2306.11113v2
2307.07605v1
2402.14810v1
2404.02106v1
IDS
```

Filenames must match the `paper` field in `data/draft_questions.json` exactly — scoring
matches on `basename(paper)` without the `.pdf` extension.
