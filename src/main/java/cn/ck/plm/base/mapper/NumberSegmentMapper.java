/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.base.mapper;

import cn.ck.plm.base.entity.NumberSegment;

import java.util.List;

/**
 * 编码规则段数据访问接口。
 *
 * <p>管理 {@code ck_number_segment} 表的 CRUD 及流水号原子递增。
 */
public interface NumberSegmentMapper {

    int insert(NumberSegment segment);

    int batchInsert(List<NumberSegment> segments);

    int update(NumberSegment segment);

    int deleteByRuleCode(String ruleCode);

    int deleteByOid(String oid);

    NumberSegment selectByOid(String oid);

    List<NumberSegment> selectByRuleCode(String ruleCode);

    /**
     * 原子递增指定 SERIAL 段的当前流水号并返回新值。
     *
     * @param oid SERIAL 段的 oid
     * @return 递增后的当前流水号
     */
    int incrementCurrentValue(String oid);

    /**
     * 原子递增并一步取回新值（UPDATE ... RETURNING）。
     *
     * <p>2026-11-28：B05 末尾启用 SERIAL 流水段后，并发建件下「先 increment 再 select」
     * 两步之间可能插入另一个事务的递增，两个线程取到同一个值 → 重号。
     * 本方法用单条 UPDATE...RETURNING 消除该窗口。
     *
     * @return 递增后的 current_value；行不存在或数据库不支持 RETURNING 时返回 null
     */
    Integer incrementAndGetCurrentValue(String oid);

    /**
     * 重置指定 SERIAL 段的流水号为起始值。
     *
     * @param oid SERIAL 段的 oid
     * @param startValue 起始值
     */
    int resetCurrentValue(String oid, int startValue);
}
