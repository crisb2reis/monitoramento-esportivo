"""Contrato da API. O frontend gera os tipos dele a partir daqui."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

Modalidade = Literal["corrida", "pedal"]
TipoDeTreino = Literal["longao", "rodagem_leve", "intervalado", "pedal_longo", "pedal_resistencia"]
# arquivo: enviado pela pessoa na tela Atividades
Origem = Literal["ficticio", "garmin", "arquivo"]
NomeFase = Literal["acordado", "rem", "leve", "profundo"]


class Situacao(BaseModel):
    origem: Origem | None
    ultimo_dia: date | None
    # O único esporte do plano. Vazio: os dois aparecem
    esporte: Modalidade | None


class Resumo(BaseModel):
    id: int
    data: date
    modalidade: Modalidade
    nome: str
    km: float | None
    minutos: float
    ritmo_s_km: int | None
    velocidade_kmh: float | None
    fc_media: int | None
    carga: float | None
    potencia: int | None


class Metricas(BaseModel):
    """O resumo gravado pelo relógio. Vazio no que ele não mediu."""

    fc_maxima: int | None
    # De 0 a 5
    efeito_aerobico: float | None
    efeito_anaerobico: float | None
    calorias_kcal: int | None
    # Respirações por minuto
    respiracao_media: int | None
    # Corrida: passos por minuto. Pedal: rotações por minuto
    cadencia_media: int | None
    cadencia_maxima: int | None
    passada_mm: int | None
    contato_solo_ms: int | None
    oscilacao_vertical_mm: int | None
    razao_vertical_pct: float | None
    subida_m: int | None
    descida_m: int | None
    altitude_maxima_m: int | None
    velocidade_maxima_kmh: float | None
    temperatura_media_c: int | None
    potencia_media: int | None
    potencia_maxima: int | None
    potencia_normalizada: int | None
    limiar_potencia: int | None
    # Potência normalizada dividida pelo limiar
    intensidade: float | None
    tss: int | None


class Serie(BaseModel):
    """Curvas do treino, com um valor a cada passo_s segundos, sem contar as pausas."""

    passo_s: int
    fc: list[int | None]
    altitude_m: list[float | None]
    cadencia: list[int | None]
    potencia: list[int | None]
    velocidade_kmh: list[float | None]


class Volta(BaseModel):
    numero: int
    km: float
    segundos: int
    ritmo_s_km: int | None
    velocidade_kmh: float | None
    fc_media: int | None
    fc_maxima: int | None
    cadencia_media: int | None
    potencia_media: int | None
    subida_m: int | None


class Detalhe(Resumo):
    # Vazio quando faltam dados para classificar
    tipo: TipoDeTreino | None
    # Verdadeiro quando a pessoa escolheu o tipo
    tipo_corrigido: bool
    batimentos_por_km: int | None
    zonas_min: list[float] | None
    trecho_km: float | None
    trechos: list[int]
    metricas: Metricas
    # Vazia em treino intervalado, curto ou sem as leituras necessárias
    deriva_pct: float | None


class DetalheCompleto(Detalhe):
    origem: Origem
    # Latitude e longitude em graus, do começo ao fim. Vazio sem GPS
    percurso: list[tuple[float, float]]
    # Vazia sem o arquivo do relógio
    serie: Serie | None
    voltas: list[Volta]


class EscolhaDeTipo(BaseModel):
    """Sem tipo, volta a valer a regra do painel."""

    tipo: TipoDeTreino | None


class Fase(BaseModel):
    fase: NomeFase
    minutos: float


class Noite(BaseModel):
    sono_min: float | None
    pontuacao: int | None
    hrv: int | None
    fc_repouso: int | None
    body_battery: int | None
    inicio: str | None
    fim: str | None
    fases: list[Fase]
    # Falso quando só se sabe o total de cada fase na noite
    fases_em_ordem: bool


class DiaDeSaude(BaseModel):
    data: date
    sono_min: float | None
    pontuacao: int | None
    hrv: int | None
    fc_repouso: int | None


class FaixaHrv(BaseModel):
    minimo: int
    maximo: int


class Hoje(BaseModel):
    # O último dia com dados, que pode ser anterior a hoje
    data: date
    hoje: date
    # Falso quando o sono desta manhã ainda não chegou do Garmin
    noite_chegou: bool
    # A última data com sono registrado
    ultima_noite: date | None
    noite: Noite
    faixa_hrv: FaixaHrv | None
    posicao_hrv: Literal["abaixo", "dentro", "acima"] | None
    media_sono_14: float | None
    media_pontuacao_14: float | None
    media_fc_repouso_7: float | None
    dias: list[DiaDeSaude]
    ultimo_treino: Resumo | None


class Volume(BaseModel):
    km: float
    minutos: int


class Semana(BaseModel):
    inicio: date
    fim: date
    quantidade: int
    corrida: Volume
    pedal: Volume


class CargaDoDia(BaseModel):
    data: date
    # Vazias enquanto não há 7 ou 42 dias de histórico
    curta: float | None
    longa: float | None


class Treino(BaseModel):
    semanas: list[Semana]
    total_ultima_min: int
    # Vazia sem quatro semanas inteiras de histórico antes da última
    media_anterior_min: int | None
    zonas_min: list[float]
    percentual_leve: int | None
    atividades_sem_fc: int
    carga: list[CargaDoDia]
    diferenca_carga_pct: int | None


class MesDeEvolucao(BaseModel):
    mes: date
    vo2_corrida: float | None
    vo2_pedal: float | None
    ritmo_leve_s_km: int | None
    potencia_20min: int | None


class Evolucao(BaseModel):
    meses: list[MesDeEvolucao]


class Marca(BaseModel):
    atividade_id: int
    data: date
    # Em segundos
    valor: int


class RecordeDeCorrida(BaseModel):
    metros: int
    # Vazio quando nenhuma corrida do ano cobre a distância
    atual: Marca | None
    # A melhor do ano antes do dia do recorde
    anterior: Marca | None
    # Superou uma marca anterior nos últimos 30 dias
    recente: bool


class PotenciaPorDuracao(BaseModel):
    segundos: int
    # Últimos 90 dias
    atual: int | None
    # Os 90 dias antes desses
    anterior: int | None


class Recordes(BaseModel):
    ano: int
    corrida: list[RecordeDeCorrida]
    potencia: list[PotenciaPorDuracao]


class ListaDeAtividades(BaseModel):
    total: int
    ultimas_4_semanas: int
    itens: list[Resumo]


class DiaDoCalendario(BaseModel):
    data: date
    futuro: bool
    # Verdadeiro quando não se sabe se houve treino
    antes_dos_dados: bool
    # Vazia quando houve treino, mas sem carga registrada
    carga: float | None
    nivel: int
    sono_min: float | None
    hrv: int | None
    treinos: list[Resumo]


class Calendario(BaseModel):
    mes: str
    meses: list[str]
    total_treinos: int
    total_min: float
    dias_sem_treino: int
    # Carga do dia a partir da qual o nível passa a ser 2 e 3
    limites_de_carga: list[int]
    dias: list[DiaDoCalendario]


class Comparacao(BaseModel):
    opcoes: list[Resumo]
    a: Detalhe | None
    b: Detalhe | None
