"""Compares final_results.json (v5 kernel output) with the README numbers (artifacts/*.json) and prints the differences."""
import json, sys
d = json.load(open(sys.argv[1])); R = d['readme_reference']
rows = [
 ('coach RMSE', d['photo_coach']['cv_rmse'], R['coach_rmse'], 0.05),
 ('species accuracy', d['species']['cv_accuracy'], R['species_accuracy'], 0.002),
 ('urgency form QWK', d['urgency']['form_only']['qwk'], R['urgency_form_qwk'], 0.01),
 ('urgency form AUC', d['urgency']['form_only']['auc'], R['urgency_form_auc'], 0.005),
 ('urgency +coach QWK', d['urgency']['form_plus_coach']['qwk'], R['urgency_qwk'], 0.01),
 ('urgency +coach AUC', d['urgency']['form_plus_coach']['auc'], R['urgency_auc'], 0.005),
 ('text AUC logreg', d['text_anomaly']['models']['logreg']['auc_unseen_templates'], R['text_auc'], 0.003),
 ('text AUC compact', d['text_anomaly']['models']['compact']['auc_unseen_templates'], R['text_auc_compact'], 0.003),
 ('text precision@90', d['text_anomaly']['models']['logreg']['precision_at_90_recall'], R['text_precision_at_90'], 0.02),
 ('scenario accuracy', d['scenarios']['status']['accuracy'], R['scenario_accuracy'], 0.001),
 ('dup FP', d['duplicates']['chosen_fp'], R['dup_v4_fp'], 0.001),
]
for e in ['exact', 'flip', 'watermark', 'color', 'jpeg40', 'crop60', 'crop60jpeg40', 'crop70off']:
    rows.append((f'dup {e}', d['duplicates']['chosen_recall'][e], R['dup_v4_recall'][e], 0.01))
print(f"{'metric':22s} {'v5':>10s} {'README':>10s} {'diff':>9s}")
for n, a, b, tol in rows:
    print(f"{n:22s} {a:10.4f} {b:10.4f} {a - b:+9.4f} {'' if abs(a - b) <= tol else '<-- differs'}")
print('\nchosen:', d['duplicates']['chosen'], '| README:', R['dup_v4_chosen'])
print('scenario matrix v5:', d['scenarios']['status']['matrix'], '| README:', R['scenario_matrix'])
print('errors:', [(e['id'], e['expected'], e['predicted']) for e in d['scenarios']['errors']])
print('per rule v5:', {k: (v['tp'], v['fp'], v['fn'], v['tn']) for k, v in d['scenarios']['per_rule'].items()})
print('onnx:', json.dumps(d['onnx']))
print('funds median:', d['funds_simulation']['funds_to_clinics_myr'])
print('runtime min:', d['runtime_min'], 'pass min:', d['pass_minutes'], 'gpu:', d['gpu'], 'steps:', d['step_minutes'])
print('exact pairs found:', d['duplicates']['exact_pairs_found'], 'cross:', d['duplicates']['cross_dataset_pairs'], 'negatives:', d['duplicates']['n_negatives'], 'removed:', d['duplicates']['n_true_duplicates_removed'])
print('phash chosen:', d['phash_calibration']['chosen'], 'negatives:', d['phash_calibration']['n_negatives'], '| text thr:', d['trust_rules']['TEXT_THRESHOLD'])
print('lang:', d['data']['language_breakdown_real'], 'failed decode:', d['data']['photos_failed_to_decode'], 'pca var:', d['duplicates']['pca128_explained_variance'])
