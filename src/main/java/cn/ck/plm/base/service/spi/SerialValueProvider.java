/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.base.service.spi;

import cn.ck.plm.base.entity.NumberSegment;
import cn.ck.plm.base.mapper.NumberSegmentMapper;
import org.springframework.stereotype.Component;

/**
 * SERIAL 类型段值提供器 —— 流水号。
 *
 * <p>生产模式 ({@code increment=true})：原子递增 current_value 并返回；
 * 预览模式 ({@code increment=false})：返回 serial_start 起始值。
 *
 * <p>需要注入 {@link NumberSegmentMapper} 来执行数据库递增操作。
 */
@Component
public class SerialValueProvider implements SegmentValueProvider {

    private final NumberSegmentMapper segmentMapper;

    public SerialValueProvider(NumberSegmentMapper segmentMapper) {
        this.segmentMapper = segmentMapper;
    }

    @Override
    public boolean supports(String segmentType) {
        return "SERIAL".equalsIgnoreCase(segmentType);
    }

    @Override
    public String generate(NumberSegment segment, boolean increment) {
        int serialValue;
        if (increment) {
            // 2026-11-28：原子一步取回（UPDATE ... RETURNING）。
            // 原来的「increment 后 select」两步之间可能插入另一个事务的递增，
            // 并发建件会拿到同一个值 → 重号（B05 已启用 SERIAL 流水段，此窗口成为真实风险）。
            Integer updatedVal = segmentMapper.incrementAndGetCurrentValue(segment.getOid());
            if (updatedVal != null) {
                serialValue = updatedVal;
            } else if (segment.getCurrentValue() != null) {
                serialValue = segment.getCurrentValue();
            } else {
                serialValue = segment.getSerialStart() != null ? segment.getSerialStart() : 1;
            }
        } else {
            // 预览：用起始值
            serialValue = segment.getSerialStart() != null ? segment.getSerialStart() : 1;
        }
        int length = segment.getSerialLength() != null ? segment.getSerialLength() : 4;
        return String.format("%0" + length + "d", serialValue);
    }
}
