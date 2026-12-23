function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Validate what was pasted, preserving the versions on which the experts worked.
 * The API independently compares them with the current exam and author identities.
 */
export function panelPacket(input: string, id: string, version: number, versions: unknown) {
  if (!input.trim() || !record(versions) || !Object.keys(versions).length) return null;
  let packet: unknown;
  try {
    packet = JSON.parse(input);
  } catch {
    return null;
  }
  if (!record(packet) || packet.test_id !== id || !record(packet.draft)) return null;
  const { expected_version, question_versions, panel } = packet.draft;
  const ids = Object.keys(versions);
  if (
    expected_version !== version ||
    !record(question_versions) ||
    Object.keys(question_versions).length !== ids.length
  )
    return null;
  if (ids.some((item) => !Number.isSafeInteger(versions[item]) || versions[item] !== question_versions[item]))
    return null;
  if (!Array.isArray(panel) || panel.length < 5 || panel.length > 30) return null;
  const members = new Set<string>();
  const rows: { expert_id: string; ratings: Record<string, number> }[] = [];
  for (const row of panel) {
    if (!record(row) || typeof row.expert_id !== "string" || !record(row.ratings)) return null;
    const member = row.expert_id.trim();
    if (!member || member.length > 40 || members.has(member.toLowerCase())) return null;
    members.add(member.toLowerCase());
    if (Object.keys(row.ratings).length !== ids.length) return null;
    const ratings: Record<string, number> = {};
    for (const key of ids) {
      const value = row.ratings[key];
      if (typeof value !== "number" || !(value >= 0 && value <= 1)) return null;
      ratings[key] = value;
    }
    rows.push({ expert_id: member, ratings });
  }
  return { expected_version, question_versions, panel: rows };
}
