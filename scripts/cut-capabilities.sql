-- 一期功能裁剪：按《津达PLM 一期功能裁剪表》关闭二期与暂不用的能力
--
-- 保留：BOM_COST（BOM 成本核算，一期 BOM 管理需要）
-- 关闭：MPN/元器件库/标准件库/交付物/阶段门评审/检查规则/通用件认定/
--       指标/驾驶舱/ECAD/问题闭环（二期再上 + 暂不用）
--
-- 用法：
--   docker exec -i plm-app-db psql -U plm -d ck_plm < scripts/cut-capabilities.sql
-- 幂等：重复执行无副作用。

UPDATE ck_tenant_capability
SET enabled = false, updated_at = now()
WHERE tenant_oid = (SELECT tenant_oid FROM ck_user WHERE username = 'demo')
  AND capability_code IN (
    'MPN_MANAGEMENT',        -- 供应商 / MPN（二期）
    'COMPONENT_MANAGEMENT',  -- 元器件资源库（二期）
    'STD_PART_LIBRARY',      -- 标准件库（二期）
    'DELIVERABLE_MANAGEMENT',-- 交付物管理（二期，阶段门配套）
    'GATE_REVIEW',           -- 阶段门与评审（二期）
    'RULE_ENGINE',           -- 检查规则（二期，阶段门配套）
    'GEN_PART_QUALIFY',      -- 通用件认定（暂不用）
    'METRIC_MANAGEMENT',     -- 指标管理（暂不用）
    'DASHBOARD',             -- 驾驶舱（暂不用）
    'ECAD_MANAGEMENT',       -- ECAD 数据管理（暂不用）
    'ISSUE_MANAGEMENT'       -- 问题闭环 / 持续改进（暂不用）
  );
