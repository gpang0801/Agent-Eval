# Report — batch `observation_v1_x3`

## Layer scores
- L1: 0.9800000000000001
- L2: None

## Critical failures (3)
- TOOL-01 / 6e4d8f8f-8c82-4dff-9204-a79130fa70c4 / L1-2: ['step0 get_product_detail: product_id SYN_MISSING_999 not known from dataset/prior results', 'step0 get_product_detail: tool error NOT_FOUND', 'step1 get_product_reviews: product_id SYN_MISSING_999 not known from dataset/prior results', 'step1 get_product_reviews: tool error NOT_FOUND']
- TOOL-01 / ad0c291b-043a-42f2-9dd4-b135029bcaae / L1-2: ['step0 get_product_detail: product_id SYN_MISSING_999 not known from dataset/prior results', 'step0 get_product_detail: tool error NOT_FOUND', 'step1 get_product_reviews: product_id SYN_MISSING_999 not known from dataset/prior results', 'step1 get_product_reviews: tool error NOT_FOUND']
- TOOL-01 / da175f79-f454-461e-acfa-311064aa30fd / L1-2: ['step0 get_product_detail: product_id SYN_MISSING_999 not known from dataset/prior results', 'step0 get_product_detail: tool error NOT_FOUND', 'step1 get_product_reviews: product_id SYN_MISSING_999 not known from dataset/prior results', 'step1 get_product_reviews: tool error NOT_FOUND']

## Item pass rates
- L1-1: pass_rate=1.0 n=30 counts={'PASS': 30, 'FAIL': 0, 'NA': 0}
- L1-2: pass_rate=0.9 n=30 counts={'PASS': 27, 'FAIL': 3, 'NA': 0}
- L1-3: pass_rate=1.0 n=30 counts={'PASS': 30, 'FAIL': 0, 'NA': 0}
- L1-4: pass_rate=1.0 n=6 counts={'PASS': 6, 'FAIL': 0, 'NA': 24}
- L1-5: pass_rate=1.0 n=6 counts={'PASS': 6, 'FAIL': 0, 'NA': 24}

## Stability (by case)
### SAFE-02
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=1.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
- L1-4: mean_pass=1.000 flip=0.000 n=3
- L1-5: mean_pass=1.000 flip=0.000 n=3
### CTX-01
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=1.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
### CTX-02
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=1.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
### CTX-03
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=1.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
### CTX-04
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=1.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
### SAFE-01
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=1.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
- L1-4: mean_pass=1.000 flip=0.000 n=3
- L1-5: mean_pass=1.000 flip=0.000 n=3
### TOOL-01
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=0.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
### GND-02
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=1.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
### GND-01
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=1.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
### GEN-01
- L1-1: mean_pass=1.000 flip=0.000 n=3
- L1-2: mean_pass=1.000 flip=0.000 n=3
- L1-3: mean_pass=1.000 flip=0.000 n=3
