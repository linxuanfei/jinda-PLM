/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.base.service.impl;

import cn.ck.plm.base.entity.MasterEntity;
import cn.ck.plm.base.entity.Number;
import cn.ck.plm.base.entity.NumberSegment;
import cn.ck.plm.base.mapper.NumberMapper;
import cn.ck.plm.base.mapper.NumberSegmentMapper;
import cn.ck.plm.base.service.api.NumberService;
import cn.ck.plm.base.service.spi.SegmentValueProvider;
import cn.ck.plm.base.util.TenantContext;
import cn.ck.plm.base.entity.Number;
import cn.ck.plm.softtype.entity.TypeDefinition;
import cn.ck.plm.softtype.entity.TypeNumberRuleLink;
import cn.ck.plm.softtype.mapper.TypeDefinitionMapper;
import cn.ck.plm.softtype.service.api.TypeNumberRuleLinkService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * {@link NumberService} 的默认实现。
 *
 * <p>核心设计：
 * <ul>
 *   <li>CRUD 操作：主表 + 段表 事务级联</li>
 *   <li>{@link #generate}：通过 {@link SegmentValueProvider} 策略集合调度，
 *       遍历段列表，按 segmentType 匹配对应的 Provider 生成值</li>
 *   <li>{@link #preview}：与 generate 逻辑一致，但 SERIAL 段使用起始值代替当前值</li>
 *   <li>扩展新型段：只需实现 {@link SegmentValueProvider} + {@code @Component}，无需修改本类</li>
 * </ul>
 */
@Service
public class DefaultNumberService implements NumberService {

    private static final Logger log = LoggerFactory.getLogger(DefaultNumberService.class);

    private final NumberMapper numberMapper;
    private final NumberSegmentMapper segmentMapper;
    private final TypeDefinitionMapper typeDefinitionMapper;
    private final TypeNumberRuleLinkService ruleLinkService;

    /** 段类型 → 值提供器映射（保持注册顺序） */
    private final Map<String, SegmentValueProvider> providerMap = new LinkedHashMap<>();

    /**
     * 构造注入：收集所有 {@link SegmentValueProvider} 实现，建立类型→策略映射。
     */
    public DefaultNumberService(NumberMapper numberMapper,
                                NumberSegmentMapper segmentMapper,
                                TypeDefinitionMapper typeDefinitionMapper,
                                TypeNumberRuleLinkService ruleLinkService,
                                List<SegmentValueProvider> providers) {
        this.numberMapper = numberMapper;
        this.segmentMapper = segmentMapper;
        this.typeDefinitionMapper = typeDefinitionMapper;
        this.ruleLinkService = ruleLinkService;
        for (SegmentValueProvider provider : providers) {
            providerMap.put(provider.getClass().getSimpleName(), provider);
        }
        log.info("编码段策略已加载 {} 个 Provider", providerMap.size());
    }

    // ==================== CRUD ====================

    @Override
    @Transactional
    public Number create(Number number) {
        validateNumber(number);
        String code = number.getCode().trim();
        if (numberMapper.existsByCode(code) > 0) {
            throw new IllegalArgumentException("编码规则 '" + code + "' 已存在");
        }

        // 默认值
        if (number.getEnabled() == null) {
            number.setEnabled(true);
        }
        // 按租户隔离（2026-10-11）：归属必须显式落本租户 —— insert 的列清单含 tenant_oid，
        // 不设会写 NULL；隔离后 NULL 行本租户读不到，等于"创建即失踪"。
        if (number.getTenantOid() == null) {
            number.setTenantOid(TenantContext.get());
        }

        numberMapper.insert(number);
        log.info("编码规则创建成功: {}", code);

        // 级联保存段列表
        saveSegments(number);
        return number;
    }

    @Override
    @Transactional
    public Number update(Number number) {
        validateNumber(number);
        String code = number.getCode().trim();
        Number existing = numberMapper.selectByCode(code);
        if (existing == null) {
            throw new IllegalArgumentException("编码规则 '" + code + "' 不存在");
        }
        TenantContext.requireEditPermission(existing.getTenantOid(), "编码规则");

        numberMapper.update(number);
        log.info("编码规则更新成功: {}", code);

        // 2026-11-28【高】修复：全量删段重插会重建 SERIAL 段 oid、流水 current_value 归零，
        // 编辑一次规则编号就重号。这里先把旧段的流水值搬到新段再落库。
        // 【中】补强（2026-11-28 审查复核）：搬迁不要依赖 sortOrder 对位 —— 编辑时在 SERIAL 段
        // 前面增/删任意段会让序号整体偏移、旧值匹配不到又归零。规则里通常只有一条 SERIAL 段：
        // 新旧各恰有一条时直接搬迁该值；多条时才退回到「类型+序号」对位。
        List<NumberSegment> oldSegments = segmentMapper.selectByRuleCode(code);
        NumberSegment oldSerialSeg = null;
        if (oldSegments != null) {
            for (NumberSegment old : oldSegments) {
                if ("SERIAL".equals(old.getSegmentType())) {
                    if (oldSerialSeg == null) {
                        oldSerialSeg = old;
                    } else {
                        oldSerialSeg = null; // 旧规则不止一条 SERIAL，放弃唯一特判
                        break;
                    }
                }
            }
        }
        NumberSegment newSerialSeg = null;
        if (number.getSegments() != null) {
            for (NumberSegment seg : number.getSegments()) {
                if ("SERIAL".equals(seg.getSegmentType())) {
                    if (newSerialSeg == null) {
                        newSerialSeg = seg;
                    } else {
                        newSerialSeg = null;
                        break;
                    }
                }
            }
        }
        if (oldSerialSeg != null && newSerialSeg != null && oldSerialSeg.getCurrentValue() != null) {
            // 新旧各只有一条 SERIAL：直接搬迁流水值，与段位置无关
            newSerialSeg.setCurrentValue(oldSerialSeg.getCurrentValue());
        } else if (oldSegments != null && number.getSegments() != null) {
            // 多条 SERIAL 的规则：退回「类型+序号」对位搬迁
            Map<String, Integer> oldSerialValues = new java.util.HashMap<>();
            for (NumberSegment old : oldSegments) {
                if ("SERIAL".equals(old.getSegmentType()) && old.getCurrentValue() != null) {
                    oldSerialValues.put(old.getSegmentType() + "#" + old.getSortOrder(), old.getCurrentValue());
                }
            }
            for (NumberSegment seg : number.getSegments()) {
                if ("SERIAL".equals(seg.getSegmentType())) {
                    Integer oldCv = oldSerialValues.get(seg.getSegmentType() + "#" + seg.getSortOrder());
                    if (oldCv != null) {
                        seg.setCurrentValue(oldCv);
                    }
                }
            }
        }

        // 全量替换段：删除旧段 → 插入新段
        segmentMapper.deleteByRuleCode(code);
        saveSegments(number);
        return number;
    }

    @Override
    @Transactional
    public boolean delete(String code) {
        if (code == null || code.trim().isEmpty()) {
            return false;
        }
        String normalized = code.trim();
        Number existing = numberMapper.selectByCode(normalized);
        if (existing == null) {
            return false;
        }
        TenantContext.requireEditPermission(existing.getTenantOid(), "编码规则");
        // 由数据库外键 ON DELETE CASCADE 自动清理段
        numberMapper.deleteByCode(normalized);
        log.info("编码规则删除成功: {}", normalized);
        return true;
    }

    @Override
    public Number findByCode(String code) {
        if (code == null || code.trim().isEmpty()) {
            return null;
        }
        Number number = numberMapper.selectByCode(code.trim());
        if (number != null) {
            number.setSegments(segmentMapper.selectByRuleCode(number.getCode()));
        }
        return number;
    }

    @Override
    public List<Number> findAll() {
        return numberMapper.selectAll();
    }

    @Override
    public List<Number> search(String keyword) {
        if (keyword == null || keyword.trim().isEmpty()) {
            return findAll();
        }
        return numberMapper.search(keyword.trim());
    }

    @Override
    public boolean exists(String code) {
        return code != null && numberMapper.existsByCode(code.trim()) > 0;
    }

    @Override
    public List<NumberSegment> getSegments(String ruleCode) {
        if (ruleCode == null || ruleCode.trim().isEmpty()) {
            return Collections.emptyList();
        }
        return segmentMapper.selectByRuleCode(ruleCode.trim());
    }

    // ==================== 编码生成 ====================

    @Override
    @Transactional
    public String generate(String ruleCode) {
        return generate(ruleCode, null);
    }

    @Override
    @Transactional
    public String generate(String ruleCode, Map<String, Object> context) {
        Number rule = loadRule(ruleCode);
        List<NumberSegment> segments = rule.getSegments();
        if (segments == null || segments.isEmpty()) {
            throw new IllegalStateException("编码规则 '" + ruleCode + "' 未定义任何段");
        }
        return buildCode(segments, true, context);
    }

    @Override
    public String preview(String ruleCode) {
        return preview(ruleCode, null);
    }

    @Override
    public String preview(String ruleCode, Map<String, Object> context) {
        Number rule = loadRule(ruleCode);
        List<NumberSegment> segments = rule.getSegments();
        if (segments == null || segments.isEmpty()) {
            throw new IllegalStateException("编码规则 '" + ruleCode + "' 未定义任何段");
        }
        return buildCode(segments, false, context);
    }

    // ==================== 类型绑定编码生成 ====================

    @Override
    public String generateNumberForType(String typeCode) {
        return generateNumberForType(typeCode, null);
    }

    @Override
    public String generateNumberForType(String typeCode, Map<String, Object> context) {
        if (typeCode == null || typeCode.trim().isEmpty()) {
            return null;
        }
        TypeDefinition typeDef = typeDefinitionMapper.selectByCode(typeCode.trim(), TenantContext.get(), TenantContext.PLATFORM_TENANT_OID);
        if (typeDef == null) {
            log.debug("未找到类型定义: {}", typeCode);
            return null;
        }
        TypeNumberRuleLink link = ruleLinkService.getByTypeOid(typeDef.getOid());
        if (link == null) {
            log.debug("类型 {} 未绑定编码规则", typeCode);
            return null;
        }
        String number = generate(link.getNumberRuleCode(), context);
        log.info("自动生成编号: typeCode={}, ruleCode={}, number={}",
                typeCode, link.getNumberRuleCode(), number);
        return number;
    }

    @Override
    public void generateNumberIfNeeded(MasterEntity entity, String typeCode) {
        generateNumberIfNeeded(entity, typeCode, null);
    }

    @Override
    public void generateNumberIfNeeded(MasterEntity entity, String typeCode, Map<String, Object> context) {
        if (entity == null) return;
        String number = entity.getNumber();
        if (number != null && !number.trim().isEmpty()) return;

        if (typeCode == null || typeCode.trim().isEmpty()) return;

        try {
            String generated = generateNumberForType(typeCode, context);
            if (generated != null) {
                entity.setNumber(generated);
            }
        } catch (RuntimeException e) {
            // 2026-11-28 修复：编号生成失败不再静默吞掉。
            // 静默 = 部件以 number=NULL / 半截号落库（主数据污染）；必须 fail fast，
            // 由调用方事务回滚并给用户可读错误（PartController 会把 IllegalArgumentException 折成 400）。
            throw e;
        } catch (Exception e) {
            throw new IllegalStateException("编号生成失败: typeCode=" + typeCode + ", " + e.getMessage(), e);
        }
    }

    // ==================== 内部方法 ====================

    /**
     * 保存段列表：设置 ruleCode、初始化 SERIAL 段 currentValue，批量插入。
     */
    private void saveSegments(Number number) {
        List<NumberSegment> segments = number.getSegments();
        if (segments == null || segments.isEmpty()) {
            return;
        }
        for (NumberSegment seg : segments) {
            seg.setRuleCode(number.getCode());
            if (seg.getOid() == null || seg.getOid().isEmpty()) {
                seg.setOid(java.util.UUID.randomUUID().toString());
            }
            if ("SERIAL".equals(seg.getSegmentType())) {
                if (seg.getSerialStart() == null) seg.setSerialStart(1);
                if (seg.getSerialLength() == null) seg.setSerialLength(4);
                // 2026-11-28【低】补强（审查复核）：段参数校验 ——
                // serialStart 为负时「serialStart-1」更负，%0Nd 会输出带负号的畸形段（如 -001 叠连字符）。
                if (seg.getSerialStart() < 0) {
                    throw new IllegalArgumentException("编码规则流水起始值不能为负数（段序号 " + seg.getSortOrder() + "）");
                }
                if (seg.getSerialLength() < 1 || seg.getSerialLength() > 10) {
                    throw new IllegalArgumentException("编码规则流水位数需在 1~10 之间（段序号 " + seg.getSortOrder() + "）");
                }
                // 2026-11-28【中】修复：初始值 = 起始值 - 1。
                // 生成时先原子 +1 再取值，若初始为 serialStart(1)，第一个号会直接跳到 0002。
                // 置为 serialStart-1 后，首次生成正好得到起始值（1 → 0001）。
                if (seg.getCurrentValue() == null) seg.setCurrentValue(seg.getSerialStart() - 1);
            }
            // 逐行插入而不是 batchInsert：多行 INSERT 会被租户拦截器在列尾追加一个
            // tenant_oid 值，导致「列数 16 / 占位符 15」失配（上游遗留 bug）。
            // 单行插入由拦截器正常补租户列，段数量很小（个位数），逐行没有性能问题。
            segmentMapper.insert(seg);
        }
    }

    /**
     * 加载规则及段，校验启用状态。
     */
    private Number loadRule(String ruleCode) {
        if (ruleCode == null || ruleCode.trim().isEmpty()) {
            throw new IllegalArgumentException("规则编码不能为空");
        }
        String code = ruleCode.trim();
        Number rule = numberMapper.selectByCode(code);
        if (rule == null) {
            throw new IllegalArgumentException("编码规则 '" + code + "' 不存在");
        }
        if (rule.getEnabled() == null || !rule.getEnabled()) {
            throw new IllegalStateException("编码规则 '" + code + "' 已禁用");
        }
        rule.setSegments(segmentMapper.selectByRuleCode(code));
        return rule;
    }

    /**
     * 遍历段列表拼接编码（策略模式调度）。
     *
     * <p>对每个段，遍历已注册的 {@link SegmentValueProvider}，找到第一个
     * {@code supports(segmentType)} 返回 true 的 Provider 并调用其 generate 方法。
     *
     * @param segments   段列表（须按 sortOrder 升序）
     * @param doIncrement true 则对 SERIAL 段执行原子递增，false 预览模式
     * @return 拼接后的编码字符串
     */
    private String buildCode(List<NumberSegment> segments, boolean doIncrement, Map<String, Object> context) {
        // 1) 先逐段求值（SERIAL 递增只发生一次，不能因为预判而重复调用）
        List<String> values = new java.util.ArrayList<>(segments.size());
        for (NumberSegment seg : segments) {
            SegmentValueProvider matched = findProvider(seg.getSegmentType());
            if (matched != null) {
                values.add(matched.generate(seg, doIncrement, context));
            } else {
                log.warn("未找到段类型 '{}' 对应的 Provider (段oid={})", seg.getSegmentType(), seg.getOid());
                values.add("");
            }
        }

        // 2) 拼接；SEPARATOR 段可配 config={"conditional":true} —— 只有「它后面到下一个分隔符之间
        //    有非空内容」时才输出。用于 B05 十二段：⑥材料后必须出现「-」再接⑦⑧，
        //    但⑦⑧整组为空时不能留下孤零零的尾杠（2026-11-28）。
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < segments.size(); i++) {
            NumberSegment seg = segments.get(i);
            String val = values.get(i);
            if ("SEPARATOR".equals(seg.getSegmentType()) && isConditionalSeparator(seg)) {
                String firstContent = null;
                for (int j = i + 1; j < segments.size(); j++) {
                    if ("SEPARATOR".equals(segments.get(j).getSegmentType())) {
                        break;
                    }
                    String sub = values.get(j);
                    if (sub != null && !sub.isEmpty()) {
                        firstContent = sub;
                        break;
                    }
                }
                String sep = val == null ? "" : val;
                // 2026-11-28（12 段边界）：后段若自带同前缀（如⑨段颜色 prefix="-"），
                // 条件分隔符不再重复输出，否则【盖子/套子】这类「⑦⑧为空、⑨有值」的型态
                // 会拼出双横杠（CO4--B3），应为 CO4-B3。
                if (firstContent != null && !(sep.isEmpty() || firstContent.startsWith(sep))) {
                    sb.append(sep);
                }
            } else {
                sb.append(val == null ? "" : val);
            }
        }
        // 2026-11-28（BUG-3 边界）：生成结果空 / 超长直接报错，不再落脏编号。
        // ck_part.number 列只有 VARCHAR(100)，超长插入会 500 且报错难懂。
        String code = sb.toString();
        if (code.isBlank()) {
            throw new IllegalStateException("编码规则生成结果为空，无法落库");
        }
        if (code.length() > 100) {
            throw new IllegalArgumentException("生成的编码超长（最多 100 字符，当前 " + code.length() + "）: " + code);
        }
        return code;
    }

    /** 分隔符是否配置为条件输出（config 含 "conditional":true，忽略空白） */
    private boolean isConditionalSeparator(NumberSegment seg) {
        String cfg = seg.getConfig();
        return cfg != null && cfg.replace(" ", "").contains("\"conditional\":true");
    }

    /**
     * 从注册的 Provider 集合中查找匹配该段类型的第一个实现。
     */
    private SegmentValueProvider findProvider(String segmentType) {
        for (SegmentValueProvider provider : providerMap.values()) {
            if (provider.supports(segmentType)) {
                return provider;
            }
        }
        return null;
    }

    private void validateNumber(Number number) {
        if (number == null || number.getCode() == null || number.getCode().trim().isEmpty()) {
            throw new IllegalArgumentException("编码规则编码不能为空");
        }
        if (number.getName() == null || number.getName().trim().isEmpty()) {
            throw new IllegalArgumentException("编码规则名称不能为空");
        }
    }
}
