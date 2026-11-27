/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.base.service.spi;

import cn.ck.plm.base.entity.NumberSegment;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * FORM_FIELD 类型段值提供器 —— 从新建实体的表单字段取值，拼进编码。
 *
 * <p>背景：料号规则里有些段（型态、型态码、P 数、颜色、电镀…）由「这个产品是什么」决定，
 * 编号引擎推不出来，只能取新建表单里工程师填的值。本 Provider 支持这类段。
 *
 * <p>段配置（{@code config} JSON）：
 * <pre>{@code
 * {
 *   "field":   "pins",                 // 必填：表单字段名（payload 键）
 *   "prefix":  "",                     // 可选：值前缀
 *   "suffix":  "P",                    // 可选：值后缀（P 数段 → "3P"）
 *   "default": "",                     // 可选：字段为空时的兜底值
 *   "map":     {"1.25mm": "1.25T"}     // 可选：值映射（表单值 → 编码段值）
 * }
 * }</pre>
 *
 * <p>生成逻辑：取 context[field] → 空则用 default → 命中 map 则替换 → 拼 prefix/suffix。
 * 上下文为空（预览、无表单场景）时输出 default 或空串 —— 不会抛异常打断创建。
 */
@Component
public class FormFieldValueProvider implements SegmentValueProvider {

    private static final Logger log = LoggerFactory.getLogger(FormFieldValueProvider.class);
    private static final ObjectMapper MAPPER = new ObjectMapper();

    @Override
    public boolean supports(String segmentType) {
        return "FORM_FIELD".equalsIgnoreCase(segmentType);
    }

    @Override
    public String generate(NumberSegment segment, boolean increment) {
        return generate(segment, increment, Collections.emptyMap());
    }

    @Override
    public String generate(NumberSegment segment, boolean increment, Map<String, Object> context) {
        String config = segment.getConfig();
        if (config == null || config.isBlank()) {
            log.warn("FORM_FIELD 段未配置 field (segmentOid={})", segment.getOid());
            return "";
        }

        String field;
        String prefix = "";
        String suffix = "";
        String defaultValue = "";
        Map<String, Object> valueMap = Collections.emptyMap();
        try {
            @SuppressWarnings("unchecked")
            Map<String, Object> configMap = MAPPER.readValue(config, Map.class);
            field = asString(configMap.get("field"));
            prefix = asString(configMap.get("prefix"));
            suffix = asString(configMap.get("suffix"));
            defaultValue = asString(configMap.get("default"));
            Object rawMap = configMap.get("map");
            if (rawMap instanceof Map) {
                @SuppressWarnings("unchecked")
                Map<String, Object> m = (Map<String, Object>) rawMap;
                valueMap = m;
            }
        } catch (Exception e) {
            log.warn("FORM_FIELD 段 config 解析失败 (segmentOid={}): {}", segment.getOid(), e.getMessage());
            return "";
        }

        if (field == null || field.isBlank()) {
            log.warn("FORM_FIELD 段 config 中未找到 field (segmentOid={})", segment.getOid());
            return "";
        }

        String value = context == null ? null : asString(context.get(field));
        if (value == null || value.isBlank()) {
            value = defaultValue == null ? "" : defaultValue;
        }
        if (value != null && !value.isBlank() && valueMap != null && valueMap.containsKey(value)) {
            value = asString(valueMap.get(value));
        }
        return (prefix == null ? "" : prefix) + (value == null ? "" : value) + (suffix == null ? "" : suffix);
    }

    private static String asString(Object value) {
        if (value == null) {
            return null;
        }
        String s = String.valueOf(value).trim();
        return s;
    }
}
