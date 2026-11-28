/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.change.entity;

import cn.ck.plm.base.entity.BaseEntity;
import cn.ck.plm.base.entity.TenantEntity;

import java.time.LocalDate;
import java.time.LocalDateTime;

/**
 * PCN（产品变更通知）—— ECN 审批通过后发布的客户通知单。
 *
 * <p>一张 ECN 最多一份 PCN（{@code notice_oid} 唯一约束）。
 * 「新旧对照」在发布时从 ECN 受影响对象（料号 / 旧版本 / 修订后版本）快照进 {@code itemsJson}，
 * 之后 ECN 对象再变也不影响已发出的通知 —— PCN 是发给客户的对外事实，必须冻结。
 */
public class ChangePcn extends BaseEntity implements TenantEntity {

    /** PCN-202611-001 */
    private String code;
    /** 标题：继承 ECN 标题 */
    private String name;
    /** 变更摘要（默认取 ECN 变更原因+执行方案，可编辑） */
    private String summary;
    /** 来源 ECN */
    private String noticeOid;
    /** 来源 ECR（追溯用，可空） */
    private String requestOid;
    /** 所属产品（系列/型号名） */
    private String productName;
    /** 变更类型：DESIGN / DOCUMENT / BOM / PROCESS / MATERIAL */
    private String changeType;
    /** 切换时间（客户侧生效日期） */
    private LocalDate effectiveDate;
    /** 新旧对照快照 JSON：[{code,name,baseVersion,resultVersion,note}] */
    private String itemsJson;
    /** PUBLISHED（发布动作即生成，单步） */
    private String status;
    private LocalDateTime publishedAt;
    private String publishedBy;
    private String tenantOid;

    public String getCode() { return code; }
    public void setCode(String code) { this.code = code; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public String getSummary() { return summary; }
    public void setSummary(String summary) { this.summary = summary; }

    public String getNoticeOid() { return noticeOid; }
    public void setNoticeOid(String noticeOid) { this.noticeOid = noticeOid; }

    public String getRequestOid() { return requestOid; }
    public void setRequestOid(String requestOid) { this.requestOid = requestOid; }

    public String getProductName() { return productName; }
    public void setProductName(String productName) { this.productName = productName; }

    public String getChangeType() { return changeType; }
    public void setChangeType(String changeType) { this.changeType = changeType; }

    public LocalDate getEffectiveDate() { return effectiveDate; }
    public void setEffectiveDate(LocalDate effectiveDate) { this.effectiveDate = effectiveDate; }

    public String getItemsJson() { return itemsJson; }
    public void setItemsJson(String itemsJson) { this.itemsJson = itemsJson; }

    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }

    public LocalDateTime getPublishedAt() { return publishedAt; }
    public void setPublishedAt(LocalDateTime publishedAt) { this.publishedAt = publishedAt; }

    public String getPublishedBy() { return publishedBy; }
    public void setPublishedBy(String publishedBy) { this.publishedBy = publishedBy; }

    @Override
    public String getTenantOid() { return tenantOid; }
    @Override
    public void setTenantOid(String tenantOid) { this.tenantOid = tenantOid; }
}
