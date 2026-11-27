/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.base.service.spi;

import cn.ck.plm.base.entity.NumberSegment;
import org.springframework.stereotype.Component;

/**
 * SEPARATOR 类型段值提供器 —— 返回分隔符固定值。
 */
@Component
public class SeparatorValueProvider implements SegmentValueProvider {

    @Override
    public boolean supports(String segmentType) {
        return "SEPARATOR".equalsIgnoreCase(segmentType);
    }

    @Override
    public String generate(NumberSegment segment, boolean increment) {
        return segment.getFixedValue() != null ? segment.getFixedValue() : "";
    }
}
