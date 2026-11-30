-- 津达简化流程（2026-11-30）：料号「定稿发布」按钮一键走两步 DRAFT→REVIEWING→PUBLISHED。
--
-- 2026-11-30 踩坑记录（勿再重演）：
-- 1. 模板迁移模型是「一个 from 状态只有一个升版目标」，不能同时保留 DRAFT→REVIEWING 与
--    DRAFT→PUBLISHED（后者会被覆盖或反过来，视读库顺序）。
-- 2. ECN 流程自动节点「修订后的对象：评审中」依赖 DRAFT→REVIEWING（修订出的 B 版先入评审），
--    删掉它会把 ECN 全流程卡死在 400。因此这里只做「确保 DRAFT→REVIEWING 存在」（幂等恢复），
--    一步发布的语义由前端「定稿发布」按钮分两步调用实现，不动模板迁移。
-- 3. 迁移行必须带 tenant_oid（跟模板 master 同租户），空租户行会被多租户过滤拦掉。
DELETE FROM ck_lifecycle_template_transition tr
WHERE tr.iteration_oid IN (
    SELECT ti.oid FROM ck_lifecycle_template t
    JOIN ck_lifecycle_template_iteration ti ON ti.master_oid = t.oid AND ti.latest
    WHERE t.code = 'STANDARD'
  )
  AND tr.from_status_code = 'DRAFT'
  AND tr.to_status_code = 'PUBLISHED';

INSERT INTO ck_lifecycle_template_transition (oid, iteration_oid, from_status_code, to_status_code, transition_type, tenant_oid)
SELECT gen_random_uuid(), ti.oid, 'DRAFT', 'REVIEWING', 'PROMOTE', t.tenant_oid
FROM ck_lifecycle_template t
JOIN ck_lifecycle_template_iteration ti ON ti.master_oid = t.oid AND ti.latest
WHERE t.code = 'STANDARD'
  AND NOT EXISTS (
    SELECT 1 FROM ck_lifecycle_template_transition tr
    WHERE tr.iteration_oid = ti.oid
      AND tr.from_status_code = 'DRAFT'
      AND tr.to_status_code = 'REVIEWING'
  );
