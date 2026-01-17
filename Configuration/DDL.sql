CREATE TABLE public.stock_price_history (
	id serial4 NOT NULL,
	symbol text NOT NULL,
	"date" date NOT NULL,
	"open" numeric(20, 8) NULL,
	high numeric(20, 8) NULL,
	low numeric(20, 8) NULL,
	"close" numeric(20, 8) NULL,
	volume int8 NULL,
	created_at timestamptz DEFAULT now() NULL,
	CONSTRAINT stock_price_history_pkey PRIMARY KEY (id),
	CONSTRAINT stock_price_pk UNIQUE (symbol, date)
);


CREATE TABLE public.raw_headlines (
	id serial4 NOT NULL,
	symbol text NULL,
	headline text NULL,
	published_at timestamptz NULL,
	raw_json jsonb NULL,
	CONSTRAINT raw_headlines_pkey PRIMARY KEY (id),
	CONSTRAINT raw_headlines_symbol_headline_published_at_key UNIQUE (symbol, headline, published_at)
);


CREATE TABLE public.rag_context (
	id serial4 NOT NULL,
	symbol text NOT NULL,
	headline text NOT NULL,
	clean_headline text NOT NULL,
	sentiment_label text NOT NULL,
	sentiment_score numeric(10, 5) NOT NULL,
	price_now numeric(20, 8) NULL,
	price_24h numeric(20, 8) NULL,
	price_7d numeric(20, 8) NULL,
	price_30d numeric(20, 8) NULL,
	pct_change_24h numeric(10, 5) NULL,
	pct_change_7d numeric(10, 5) NULL,
	pct_change_30d numeric(10, 5) NULL,
	published_at timestamptz NULL,
	raw_json jsonb NULL,
	created_at timestamptz DEFAULT now() NULL,
	embedding public.vector NULL,
	CONSTRAINT rag_context_pkey PRIMARY KEY (id)
);