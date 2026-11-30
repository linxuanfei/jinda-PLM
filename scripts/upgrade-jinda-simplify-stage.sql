-- 津达简化流程（2026-11-30）：系列页阶段内默认只留「物料清单 + 研发资料」。
-- 交付件 / 阶段门（含评审）/ 检查规则 三个页签关闭（能力开关 enabled=false，后台随时可再开）。
-- 文档管理（研发资料）不受影响，保留。
UPDATE ck_tenant_capability
SET enabled = false,
    updater = 'upgrade-jinda-simplify-stage',
    updated_at = CURRENT_TIMESTAMP
WHERE tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
  AND capability_code IN ('DELIVERABLE_MANAGEMENT', 'GATE_REVIEW', 'RULE_ENGINE');
