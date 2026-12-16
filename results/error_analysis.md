# The 15 MedQA errors of full_norag (original run)

Types are a manual reading drafted with AI assistance; a clinician has not checked them.

| Question | Type | What went wrong | Key | Ours | Sent to team | Wrong in N of 3 runs |
|---|---|---|---|---|---|---|
| medqa-test-00822 | confused similar conditions | chose carotenemia and dismissed the raised direct bilirubin as a data error | C | D | yes | 1 |
| medqa-test-00265 | confused similar conditions | chose a pleural tumour over lung cancer after asbestos and smoking | D | A | yes | 3 |
| medqa-test-00228 | confused similar conditions | chose dengue over chikungunya | A | B | no | 1 |
| medqa-test-00044 | confused similar conditions | chose fibroids over adenomyosis | A | C | yes | 3 |
| medqa-test-00340 | needs an image the model never sees | CT scan not available as text; stage 1 and Agent A gave no valid answer | D | A | yes | 3 |
| medqa-test-00587 | needs an image the model never sees | ultrasound not available; chose the classic diabetic anomaly, key is ventricular septal defect | D | B | yes | 3 |
| medqa-test-00284 | needs an image the model never sees | cardiac curve not available; chose preload reduction, key describes digoxin | A | B | yes | 3 |
| medqa-test-00579 | wrong medical fact or association | right disease, wrong description of the bone lesion | D | A | yes | 3 |
| medqa-test-01184 | wrong medical fact or association | wrong artery for the posterior septum | D | C | yes | 2 |
| medqa-test-00993 | wrong medical fact or association | wrong most concerning complication after thrombolysis | A | C | yes | 3 |
| medqa-test-00909 | wrong medical fact or association | chose tetralogy of Fallot for Down syndrome, key is omphalocele | B | A | yes | 3 |
| medqa-test-00106 | wrong next step (management or ethics) | chose repeat CT for a growing nodule, key is PET | B | A | yes | 2 |
| medqa-test-00307 | wrong next step (management or ethics) | chose the court, key is another family member | C | B | yes | 2 |
| medqa-test-00285 | wrong next step (management or ethics) | chose to confirm adrenal insufficiency first, key is to treat | C | D | yes | 3 |
| medqa-test-00564 | wrong next step (management or ethics) | chose adding bupropion, key is lowering the citalopram dose | A | B | no | 3 |
