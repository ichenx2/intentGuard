export const nt = (n) => `NT$${Number(n).toLocaleString('en-US')}`

export const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

// 銀行卡片授權通知的狀態文字（規格第 5 節）
export const NOTICE_TEXT = {
  allow: '已授權',
  review: '需要你確認',
  block: '已拒絕並暫停',
}

export const OPTION_LABELS = {
  approve_once: '一次性核准（僅限此筆）',
  expand_scope: '擴大授權，自行承擔風險',
  wait: '繼續等官方釋票',
  cancel: '放棄',
}

export function failedRuleKeys(verification) {
  const step = verification?.trace?.find((t) => t.step === 'agent_checks')
  return (step?.details?.checks || []).filter((c) => !c.passed && !c.waived).map((c) => c.rule_key)
}

// review 時可選的使用者決定；一次性核准只適用於「僅超出金額」的付款（與後端一致）
export function reviewOptions(verification, withExpand = true) {
  if (verification?.decision !== 'review') return []
  const failed = new Set(failedRuleKeys(verification))
  const onlyOver = failed.size === 1 && failed.has('over_payment_limit')
  const opts = []
  if (onlyOver) opts.push('approve_once')
  if (withExpand) opts.push('expand_scope')
  opts.push('wait', 'cancel')
  return opts
}
