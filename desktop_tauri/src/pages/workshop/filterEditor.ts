export interface ImportedRule {
  index: number;
  raw_block: string;
  enabled: boolean;
}

export interface ImportedGroup {
  name: string;
  enabled: boolean;
  rules: ImportedRule[];
}

export function readFilterGroups(tree: { rules: ImportedRule[] }[]): ImportedGroup[] {
  return tree.map((group, i) => ({
    name: `分组 ${i + 1}`,
    enabled: true,
    rules: group.rules.map(({ index, raw_block }) => ({ index, raw_block, enabled: true })),
  }));
}

// A group can appear more than once between other rules. Always rebuild by
// source order: first-match and Continue both depend on this, not on the tree.
export function activeFilterText(groups: ImportedGroup[]): string {
  const rules = groups.filter(g => g.enabled).flatMap(g => g.rules.filter(r => r.enabled));
  if (!rules.length) throw new Error('请至少启用一条规则。');
  return rules.sort((a, b) => a.index - b.index).map(rule => {
    if (!/^\s*(?:Show|Hide|Minimal)\b/.test(rule.raw_block)) {
      throw new Error(`请检查第 ${rule.index + 1} 条规则的开头。`);
    }
    return rule.raw_block.trim();
  }).join('\n\n') + '\n';
}

// Keep external sound paths out of the editor while retaining the actual
// references, including paths containing spaces or '#' inside quotes.
export function editFilterRule(rule: ImportedRule) {
  const sounds = new Map<string, string>();
  const text = rule.raw_block.replace(
    /^([ \t]*CustomAlertSound(?:Optional)?[ \t]+)("[^"\r\n]*"|[^\s#]+)/gm,
    (_, directive, name) => {
      const key = `"@音效${sounds.size + 1}"`;
      sounds.set(key, name);
      return directive + key;
    },
  );
  return { index: rule.index, text, sounds };
}

export function commitFilterRule(groups: ImportedGroup[], edit: ReturnType<typeof editFilterRule>): ImportedGroup[] {
  const raw_block = edit.text.replace(/"@音效\d+"/g, key => {
    const path = edit.sounds.get(key);
    if (!path) throw new Error('音效编号不存在，请保留原编号或填写新的相对文件名。');
    return path;
  });
  if (!/^\s*(Show|Hide|Minimal)\b/.test(raw_block) ||
      (raw_block.match(/^\s*(?:Show|Hide|Minimal)\b/gm) || []).length !== 1) {
    throw new Error('每个规则框应填写一条以 Show 或 Hide 开头的规则。');
  }
  return groups.map(group => ({
    ...group,
    rules: group.rules.map(r => r.index === edit.index ? { ...r, raw_block } : r),
  }));
}
