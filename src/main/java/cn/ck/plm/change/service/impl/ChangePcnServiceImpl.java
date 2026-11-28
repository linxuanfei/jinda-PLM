/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.change.service.impl;

import cn.ck.plm.base.util.TenantContext;
import cn.ck.plm.base.util.UserContext;
import cn.ck.plm.change.entity.ChangeAffectedObject;
import cn.ck.plm.change.entity.ChangeNotice;
import cn.ck.plm.change.entity.ChangePcn;
import cn.ck.plm.change.flow.ChangeNoticeFlow;
import cn.ck.plm.change.mapper.ChangeAffectedObjectMapper;
import cn.ck.plm.change.mapper.ChangeNoticeMapper;
import cn.ck.plm.change.mapper.ChangePcnMapper;
import cn.ck.plm.change.service.api.ChangePcnService;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * PCN 发布与查询实现。
 *
 * <p>发布门控：ECN 处于 APPROVED / IN_WORK / COMPLETED（审批通过后的任意时点）才允许发布；
 * 一张 ECN 只有一份 PCN（表级唯一约束 + 服务层查重双保险）。
 */
@Service
public class ChangePcnServiceImpl implements ChangePcnService {

    private static final Logger log = LoggerFactory.getLogger(ChangePcnServiceImpl.class);

    private static final Set<String> PUBLISHABLE_STATUSES = Set.of(
            ChangeNoticeFlow.APPROVED, ChangeNoticeFlow.IN_WORK, ChangeNoticeFlow.COMPLETED);

    private final ChangePcnMapper mapper;
    private final ChangeNoticeMapper noticeMapper;
    private final ChangeAffectedObjectMapper affectedMapper;
    private final ObjectMapper objectMapper;

    public ChangePcnServiceImpl(ChangePcnMapper mapper,
                                ChangeNoticeMapper noticeMapper,
                                ChangeAffectedObjectMapper affectedMapper,
                                ObjectMapper objectMapper) {
        this.mapper = mapper;
        this.noticeMapper = noticeMapper;
        this.affectedMapper = affectedMapper;
        this.objectMapper = objectMapper;
    }

    @Override
    @Transactional
    public ChangePcn publishForNotice(String noticeOid, LocalDate effectiveDate, String summary) {
        ChangeNotice notice = noticeMapper.selectByOid(noticeOid);
        if (notice == null) {
            throw new IllegalArgumentException("变更通告不存在: " + noticeOid);
        }
        if (notice.getStatus() == null || !PUBLISHABLE_STATUSES.contains(notice.getStatus())) {
            throw new IllegalArgumentException("当前通告状态（" + notice.getStatus()
                    + "）不允许发布 PCN，需审批通过后（APPROVED/IN_WORK/COMPLETED）才能发布");
        }
        if (mapper.selectByNoticeOid(noticeOid) != null) {
            throw new IllegalArgumentException("该通告已发布过 PCN，一张 ECN 只能发布一份");
        }
        if (effectiveDate == null) {
            throw new IllegalArgumentException("切换时间（生效日期）不能为空");
        }
        List<ChangeAffectedObject> objects = affectedMapper.selectByNotice(noticeOid);
        if (objects == null || objects.isEmpty()) {
            throw new IllegalArgumentException("该通告没有受影响对象，无法发布 PCN");
        }

        ChangePcn pcn = new ChangePcn();
        pcn.setCode(nextCode());
        pcn.setName(notice.getName());
        pcn.setSummary(resolveSummary(summary, notice));
        pcn.setNoticeOid(noticeOid);
        pcn.setRequestOid(notice.getRequestOid());
        pcn.setProductName(notice.getProductName());
        pcn.setChangeType(notice.getChangeType());
        pcn.setEffectiveDate(effectiveDate);
        pcn.setItemsJson(snapshotItems(objects));
        pcn.setStatus("PUBLISHED");
        pcn.setPublishedAt(LocalDateTime.now());
        pcn.setPublishedBy(UserContext.get());
        pcn.setTenantOid(TenantContext.get());
        pcn.setCreator(UserContext.get());
        pcn.setCreatedAt(LocalDateTime.now());
        pcn.setUpdatedAt(LocalDateTime.now());
        mapper.insert(pcn);
        log.info("PCN 发布: code={}, noticeOid={}, by={}", pcn.getCode(), noticeOid, pcn.getPublishedBy());
        return pcn;
    }

    /** 编号：PCN-yyyyMM-三位流水（租户内按月递增，删单会重号属于可接受运维场景） */
    private String nextCode() {
        String prefix = "PCN-" + LocalDate.now().format(DateTimeFormatter.ofPattern("yyyyMM")) + "-";
        int seq = mapper.countByCodePrefix(prefix, TenantContext.get()) + 1;
        return prefix + String.format("%03d", seq);
    }

    /** 摘要：表单没填时用 ECN 的变更原因 + 执行方案兜底 */
    private String resolveSummary(String summary, ChangeNotice notice) {
        if (summary != null && !summary.isBlank()) {
            return summary.trim();
        }
        StringBuilder sb = new StringBuilder();
        if (notice.getReason() != null && !notice.getReason().isBlank()) {
            sb.append("变更原因：").append(notice.getReason().trim());
        }
        if (notice.getProposal() != null && !notice.getProposal().isBlank()) {
            if (sb.length() > 0) sb.append("；");
            sb.append("执行方案：").append(notice.getProposal().trim());
        }
        String resolved = sb.toString();
        return resolved.length() > 4000 ? resolved.substring(0, 4000) : resolved;
    }

    /** 新旧对照快照：发布时冻结受影响对象（料号/名称/旧版本/修订后版本/备注） */
    private String snapshotItems(List<ChangeAffectedObject> objects) {
        List<Map<String, Object>> items = new ArrayList<>(objects.size());
        for (ChangeAffectedObject o : objects) {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("entityType", o.getEntityType());
            item.put("code", o.getEntityCode());
            item.put("name", o.getEntityName());
            item.put("baseVersion", o.getBaseVersion());
            item.put("resultVersion", o.getResultVersion());
            item.put("note", o.getNote());
            items.add(item);
        }
        try {
            return objectMapper.writeValueAsString(items);
        } catch (Exception e) {
            log.warn("PCN 新旧对照序列化失败，落空数组: {}", e.getMessage());
            return "[]";
        }
    }

    @Override
    public List<ChangePcn> list(String keyword) {
        return mapper.selectList(TenantContext.get(), keyword);
    }

    @Override
    public ChangePcn getByOid(String oid) {
        return mapper.selectByOid(oid);
    }

    @Override
    public ChangePcn getByNoticeOid(String noticeOid) {
        return mapper.selectByNoticeOid(noticeOid);
    }

    @Override
    public void deleteByOid(String oid) {
        mapper.deleteByOid(oid);
    }
}
