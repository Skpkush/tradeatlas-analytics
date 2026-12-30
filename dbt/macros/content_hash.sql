{#- Fingerprint of the listed values only. Use it where a source changes internal IDs between downloads,
    which would make every row look revised. -#}
{% macro content_hash(columns) -%}
md5(concat_ws('|'{% for c in columns %}, coalesce(cast({{ c }} as string), '~'){% endfor %}))
{%- endmacro %}
