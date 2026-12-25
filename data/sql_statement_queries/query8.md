# Query8
## Description
Retrieve BRCA1 expression measurements for samples carrying at least one BRCA1 missense variant, together with the number of distinct qualifying alternative alleles carried by each sample. This tests the integrated retrieval of genomic and transcriptomic data (annotation → allele → genotype → sample → expression).

This query is specific to vcf2db, as the other solutions do not support transcriptomic data. The expression data are synthetic (generated with `gen_synthetic_transcriptomics.py` from the vcf2db repository), so the query measures retrieval performance only and has no biological interpretation.

## vcf2db
```sql
WITH qualifying_alts AS (
  SELECT DISTINCT a.id AS alt_id, a.variant_id, ann.gene AS ensembl_gene_id
  FROM annotations ann
  JOIN variant_annotations va ON va.annotation_id = ann.id
  JOIN alts a ON a.id = va.alt_id
  WHERE ann.symbol = 'BRCA1'
    AND ann.consequence = 'missense_variant'
    AND ann.allele = a.alt
),
allele_index AS (
  SELECT q.alt_id, q.ensembl_gene_id,
         (SELECT COUNT(*) FROM alts a2
          WHERE a2.variant_id = q.variant_id AND a2.id <= q.alt_id) AS allele_idx
  FROM qualifying_alts q
),
carriers AS (
  SELECT g.sample_id, ai.ensembl_gene_id,
         COUNT(DISTINCT ai.alt_id) AS qualifying_alt_count
  FROM allele_index ai
  JOIN genotypes g ON g.alt_id = ai.alt_id
  WHERE ai.allele_idx::text = ANY (regexp_split_to_array(g.genotype, '[/|]'))
  GROUP BY g.sample_id, ai.ensembl_gene_id
)
SELECT s.sample_name,
       c.ensembl_gene_id AS gene_id,
       c.qualifying_alt_count,
       ge.raw_count,
       ge.normalized_count AS normalized_expression,
       (ge.id IS NOT NULL) AS expression_available
FROM carriers c
JOIN samples s ON s.id = c.sample_id
LEFT JOIN genes gn ON gn.gene_id = c.ensembl_gene_id
LEFT JOIN gene_expression ge ON ge.gene_id = gn.id AND ge.sample_id = c.sample_id
ORDER BY s.sample_name;
```
