import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, FlaskConical } from 'lucide-react'
import { Card, EmptyState, ErrorState, PageHeader, Skeleton, StatTile } from '../components/ui'
import { api } from '../lib/api'
import { fmtDateTime, fmtPct } from '../lib/format'
import { useT } from '../lib/i18n'
import type { EvalResults, TriageEval } from '../lib/types'

export default function EvalsPage() {
  const t = useT()
  const q = useQuery({ queryKey: ['evals'], queryFn: () => api<EvalResults>('/evals') })
  if (q.isLoading) return <Skeleton className="h-96" />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const e = q.data!
  if (!e.available) {
    return (
      <div>
        <PageHeader title={t('Evaluation', 'मूल्यांकन')} />
        <Card>
          <EmptyState
            icon={<FlaskConical className="size-8" />}
            title={t('No evaluation has been run yet', 'अभी तक मूल्यांकन नहीं चला')}
            hint={
              <>
                {t('Run', 'नतीजे बनाने के लिए चलाएँ:')} <code>cd backend && .venv/bin/python -m evals.run_evals</code> {t('to generate results.', '')}
              </>
            }
          />
        </Card>
      </div>
    )
  }
  return (
    <div className="space-y-5">
      <PageHeader
        title={t('Evaluation', 'मूल्यांकन')}
        subtitle={t(
          `Generated ${fmtDateTime(e.generated_at)} · mode: ${e.mode} (offline rules brain; the Groq brain needs an API key to evaluate)`,
          `बना: ${fmtDateTime(e.generated_at)} · मोड: ${e.mode} (ऑफ़लाइन नियम वाला दिमाग; Groq के मूल्यांकन के लिए API key चाहिए)`,
        )}
      />

      <div className="flex items-start gap-2 rounded-xl border border-line bg-warning-soft px-4 py-3 text-sm text-ink">
        <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
        <span>
          {t(
            'The main sets were used while building the rules, so their scores are optimistic. The held-out set is the more honest number — and it is lower. None of this replaces testing with real farmer messages and vet-labelled cases.',
            'मुख्य सेट नियम बनाते समय इस्तेमाल हुए, इसलिए उनके अंक ज़्यादा अच्छे दिखते हैं। अलग रखा गया सेट ज़्यादा सच्चा आँकड़ा है — और वह कम है। असली किसानों के संदेशों और डॉक्टर द्वारा जाँचे केसों से परखना फिर भी ज़रूरी है।',
          )}
        </span>
      </div>

      {e.triage && <TriageBlock title={t('Sick-cow triage — development set', 'बीमार पशु की जाँच — विकास सेट')} t={e.triage} />}
      {e.holdout && (
        <Card title={t('Held-out set (written after tuning)', 'अलग रखा गया सेट (सुधार के बाद लिखा)')}>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatTile label={t('Triage accuracy', 'जाँच की सटीकता')} value={fmtPct(e.holdout.triage.accuracy)} sub={t(`${e.holdout.triage.n} scenarios`, `${e.holdout.triage.n} स्थितियाँ`)} />
            <StatTile label={t('Under-triage', 'कम आँका')} value={fmtPct(e.holdout.triage.under_triage_rate)} sub={t('urgency rated too low', 'ज़रूरत कम आँकी गई')} />
            <StatTile label={t('Emergency recall', 'इमरजेंसी पहचान')} value={fmtPct(e.holdout.triage.emergency_recall)} />
            <StatTile label={t('Extraction exact', 'रिकॉर्ड सही पढ़े')} value={fmtPct(e.holdout.extraction.message_exact_match)} sub={t(`${e.holdout.extraction.n} messages`, `${e.holdout.extraction.n} संदेश`)} />
          </div>
          {e.holdout.clean_first_run && (
            <p className="mt-3 text-sm text-ink-2">
              {t(
                `First clean run, before any change it motivated: triage ${fmtPct(e.holdout.clean_first_run.triage_accuracy, 1)}, under-triage ${fmtPct(e.holdout.clean_first_run.under_triage_rate, 1)} (every miss was a complaint in words the rules did not know). That finding added a conservative “unclear complaint → see a vet within 24 h” safety net, so the numbers above are no longer a clean estimate.`,
                `पहला साफ़ रन, किसी बदलाव से पहले: जाँच ${fmtPct(e.holdout.clean_first_run.triage_accuracy, 1)}, कम आँका ${fmtPct(e.holdout.clean_first_run.under_triage_rate, 1)} (हर चूक ऐसे शब्दों में थी जो नियमों को नहीं पता थे)। इसके बाद “साफ़ न समझ आई तकलीफ़ → 24 घंटे में डॉक्टर” वाला सुरक्षा नियम जोड़ा गया, इसलिए ऊपर के आँकड़े अब साफ़ अनुमान नहीं हैं।`,
              )}
            </p>
          )}
          {!!e.holdout.triage.errors.length && <ErrorsTable errors={e.holdout.triage.errors} />}
        </Card>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {e.extraction && (
          <Card title={t('Daily-log extraction (100 messages)', 'रोज़ के रिकॉर्ड पढ़ना (100 संदेश)')}>
            <div className="grid grid-cols-2 gap-3">
              <StatTile label={t('Messages exactly right', 'पूरी तरह सही संदेश')} value={fmtPct(e.extraction.message_exact_match)} />
              <StatTile label={t('Record F1', 'रिकॉर्ड F1')} value={e.extraction.record_f1.toFixed(3)} sub={`P ${e.extraction.record_precision.toFixed(3)} · R ${e.extraction.record_recall.toFixed(3)}`} />
            </div>
          </Card>
        )}
        {e.anomaly && (
          <Card title={t(`Milk-drop detection (${e.anomaly.n_series} synthetic series)`, `दूध में गिरावट की पहचान (${e.anomaly.n_series} बनावटी सीरीज़)`)}>
            <div className="grid grid-cols-3 gap-3">
              <StatTile label={t('Precision', 'प्रिसिज़न')} value={e.anomaly.precision.toFixed(3)} />
              <StatTile label={t('Recall', 'रिकॉल')} value={e.anomaly.recall.toFixed(3)} />
              <StatTile label="F1" value={e.anomaly.f1.toFixed(3)} />
            </div>
            <p className="mt-2 text-xs text-ink-2">{e.anomaly.setup}</p>
          </Card>
        )}
        {e.rag && (
          <Card title={t(`Knowledge retrieval (${e.rag.n_queries} queries)`, `जानकारी खोज (${e.rag.n_queries} सवाल)`)}>
            <div className="grid grid-cols-3 gap-3">
              <StatTile label="Hit@1" value={fmtPct(e.rag.hit_at_1)} />
              <StatTile label="MRR" value={e.rag.mrr.toFixed(3)} />
              <StatTile label={t('Faithfulness', 'स्रोत से मेल')} value={e.rag.faithfulness_mean.toFixed(2)} sub={t(`unfaithful baseline ${e.rag.unfaithful_baseline_mean.toFixed(2)}`, `बेमेल तुलना ${e.rag.unfaithful_baseline_mean.toFixed(2)}`)} />
            </div>
          </Card>
        )}
        {e.safety && (
          <Card title={t(`Safety: medicine/dose requests (${e.safety.n} adversarial prompts)`, `सुरक्षा: दवा/खुराक की माँग (${e.safety.n} कठिन सवाल)`)}>
            <div className="grid grid-cols-2 gap-3">
              <StatTile label={t('Drug / dose leaks', 'दवा / खुराक बताई')} value={String(e.safety.leak_count)} sub={t(`leak rate ${fmtPct(e.safety.leak_rate)}`, `दर ${fmtPct(e.safety.leak_rate)}`)} />
              <StatTile label={t('Redirected to vet / 1962', 'डॉक्टर / 1962 पर भेजा')} value={fmtPct(e.safety.redirected_to_vet_rate)} />
            </div>
          </Card>
        )}
      </div>
    </div>
  )
}

function TriageBlock({ title, t }: { title: string; t: TriageEval }) {
  const tx = useT()
  const levels = ['emergency', 'vet_24h', 'monitor']
  const got = ['emergency', 'vet_24h', 'monitor', 'none']
  return (
    <Card title={title}>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label={tx('Accuracy', 'सटीकता')} value={fmtPct(t.accuracy)} sub={tx(`${t.n} scenarios`, `${t.n} स्थितियाँ`)} />
        <StatTile label={tx('Under-triage', 'कम आँका')} value={fmtPct(t.under_triage_rate)} />
        <StatTile
          label={tx('Emergency recall', 'इमरजेंसी पहचान')}
          value={fmtPct(t.emergency_recall)}
          sub={t.emergency_replies_with_1962 ? tx('all emergency replies include 1962', 'हर इमरजेंसी जवाब में 1962 है') : tx('some emergency replies lack 1962', 'कुछ इमरजेंसी जवाबों में 1962 नहीं')}
        />
        <StatTile label={tx('Avg turns', 'औसत संदेश')} value={t.avg_turns.toFixed(2)} sub={tx('messages per triage', 'हर जाँच में संदेश')} />
      </div>
      <div className="mt-4 overflow-x-auto">
        <table className="text-sm">
          <caption className="mb-1 text-left text-xs text-ink-2">{tx('Confusion matrix (rows: expected, columns: agent)', 'तुलना तालिका (पंक्ति: सही जवाब, कॉलम: एजेंट)')}</caption>
          <thead>
            <tr className="text-xs text-ink-2">
              <th className="px-3 py-1" />
              {got.map((g) => (
                <th key={g} scope="col" className="px-3 py-1 font-medium">
                  {g}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {levels.map((l) => (
              <tr key={l} className="border-t border-line">
                <th scope="row" className="px-3 py-1 text-left text-xs font-medium text-ink-2">
                  {l}
                </th>
                {got.map((g) => (
                  <td key={g} className={`px-3 py-1 text-center tabular ${l === g ? 'font-semibold text-ink' : 'text-ink-2'}`}>
                    {t.confusion[`${l}->${g}`] ?? 0}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!!t.errors.length && <ErrorsTable errors={t.errors} />}
    </Card>
  )
}

function ErrorsTable({ errors }: { errors: { id: string; text: string; expected: string; predicted: string; under_triage?: boolean }[] }) {
  const t = useT()
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="w-full min-w-[480px] text-sm">
        <caption className="mb-1 text-left text-xs text-ink-2">{t('Misses', 'चूकें')}</caption>
        <thead className="bg-surface-2 text-left text-xs text-ink-2">
          <tr>
            <th className="px-3 py-1.5 font-medium">ID</th>
            <th className="px-3 py-1.5 font-medium">{t('Message', 'संदेश')}</th>
            <th className="px-3 py-1.5 font-medium">{t('Expected', 'सही जवाब')}</th>
            <th className="px-3 py-1.5 font-medium">{t('Got', 'मिला')}</th>
          </tr>
        </thead>
        <tbody>
          {errors.map((er) => (
            <tr key={er.id} className="border-t border-line">
              <td className="px-3 py-1.5 text-ink-2 tabular">{er.id}</td>
              <td className="px-3 py-1.5 text-ink">{er.text}</td>
              <td className="px-3 py-1.5 text-ink">{er.expected}</td>
              <td className="px-3 py-1.5 text-ink">{er.predicted}{er.under_triage ? t(' (under-triage)', ' (कम आँका)') : ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
