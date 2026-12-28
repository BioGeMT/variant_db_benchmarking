--
-- PostgreSQL database dump
--

-- Dumped from database version 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1)
-- Dumped by pg_dump version 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: gene_expression; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.gene_expression (
    id integer NOT NULL,
    sample_id integer NOT NULL,
    gene_id integer NOT NULL,
    raw_count integer DEFAULT 0 NOT NULL,
    normalized_count numeric(10,4)
);


--
-- Name: gene_expression_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.gene_expression_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: gene_expression_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.gene_expression_id_seq OWNED BY public.gene_expression.id;


--
-- Name: genes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.genes (
    id integer NOT NULL,
    gene_id character varying(255) NOT NULL,
    gene_name character varying(255),
    gene_type character varying(100),
    chromosome character varying(50) NOT NULL,
    start_position integer NOT NULL,
    end_position integer NOT NULL,
    strand character(1)
);


--
-- Name: genes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.genes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: genes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.genes_id_seq OWNED BY public.genes.id;


--
-- Name: gene_expression id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gene_expression ALTER COLUMN id SET DEFAULT nextval('public.gene_expression_id_seq'::regclass);


--
-- Name: genes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.genes ALTER COLUMN id SET DEFAULT nextval('public.genes_id_seq'::regclass);


--
-- Name: gene_expression gene_expression_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gene_expression
    ADD CONSTRAINT gene_expression_pkey PRIMARY KEY (id);


--
-- Name: gene_expression gene_expression_sample_id_gene_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gene_expression
    ADD CONSTRAINT gene_expression_sample_id_gene_id_key UNIQUE (sample_id, gene_id);


--
-- Name: genes genes_gene_id_chromosome_start_position_end_position_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.genes
    ADD CONSTRAINT genes_gene_id_chromosome_start_position_end_position_key UNIQUE (gene_id, chromosome, start_position, end_position);


--
-- Name: genes genes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.genes
    ADD CONSTRAINT genes_pkey PRIMARY KEY (id);


--
-- Name: idx_expression_count; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_expression_count ON public.gene_expression USING btree (normalized_count);


--
-- Name: idx_expression_gene; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_expression_gene ON public.gene_expression USING btree (gene_id);


--
-- Name: idx_expression_sample; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_expression_sample ON public.gene_expression USING btree (sample_id);


--
-- Name: idx_genes_chr; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_genes_chr ON public.genes USING btree (chromosome);


--
-- Name: idx_genes_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_genes_id ON public.genes USING btree (gene_id);


--
-- Name: idx_genes_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_genes_name ON public.genes USING btree (gene_name);


--
-- Name: idx_genes_position; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_genes_position ON public.genes USING btree (chromosome, start_position, end_position);


--
-- Name: idx_genes_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_genes_type ON public.genes USING btree (gene_type);


--
-- Name: gene_expression gene_expression_gene_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gene_expression
    ADD CONSTRAINT gene_expression_gene_id_fkey FOREIGN KEY (gene_id) REFERENCES public.genes(id) ON DELETE CASCADE;


--
-- Name: gene_expression gene_expression_sample_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gene_expression
    ADD CONSTRAINT gene_expression_sample_id_fkey FOREIGN KEY (sample_id) REFERENCES public.samples(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete

