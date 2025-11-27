import pdfplumber
from pypdf import PdfReader, PdfWriter # 💡 Melhoria: Usando pypdf (sucessor do PyPDF2)
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import letter
from io import BytesIO
import os
import re # Para limpeza de nome de arquivo mais eficiente
from pathlib import Path
import logging
import pandas as pd # Mantido para leitura de planilha

# --- Configurações e Constantes ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

NOME_FONTE_CUSTOM = 'FonteCertificado' # Constante para o nome da fonte
CARACTERES_INVALIDOS_REGEX = r'[<>:"/\\|?*]' # Regex para limpeza de nome de arquivo

class GeradorCertificados:
    """
    Classe para gerar certificados em lote a partir de um template PDF e dados de planilha.
    Prioriza a separação de responsabilidades e eliminação de duplicação.
    """
    def __init__(self, fonte_path='ITCBLKAD.TTF', tamanho_fonte=30, cor_fonte=(0, 0, 0)):
        # 💡 Melhoria: Estado da fonte configurado no init e método privado para o nome
        self.fonte_path = fonte_path
        self.tamanho_fonte = tamanho_fonte
        self.cor_fonte = cor_fonte # RGB (0-1): (0,0,0)=preto
        self._fonte_registrada = False
        self._registrar_fonte() # Chama a função no construtor

    def _registrar_fonte(self):
        """Método interno para registrar a fonte personalizada."""
        if self._fonte_registrada:
            return

        try:
            if os.path.exists(self.fonte_path):
                pdfmetrics.registerFont(TTFont(NOME_FONTE_CUSTOM, self.fonte_path))
                self._fonte_registrada = True
                logger.info(f"✅ Fonte {self.fonte_path} registrada como '{NOME_FONTE_CUSTOM}'.")
            else:
                logger.warning(f"⚠️ Fonte {self.fonte_path} não encontrada. Usando padrão Helvetica-Bold.")
                self._fonte_registrada = False
        except Exception as e:
            logger.error(f"❌ Erro ao registrar fonte: {e}")
            self._fonte_registrada = False

    def _get_nome_fonte(self):
        """Retorna o nome da fonte a ser usada no canvas."""
        return NOME_FONTE_CUSTOM if self._fonte_registrada else 'Helvetica-Bold'

    @staticmethod
    def encontrar_coordenadas_marcador(pdf_path: str):
        """
        Analisa a primeira página do PDF e imprime as coordenadas de todos os textos.
        Método Estático (ou fora da classe) pois não depende do estado da instância.
        """
        logger.info("🔍 Analisando PDF para encontrar coordenadas...")
        
        if not os.path.exists(pdf_path):
            logger.error(f"❌ PDF não encontrado: {pdf_path}")
            return

        try:
            with pdfplumber.open(pdf_path) as pdf:
                if not pdf.pages:
                    logger.error("❌ PDF não possui páginas")
                    return
                    
                page = pdf.pages[0]
                # 💡 Melhoria: Usar page.chars ou page.extract_text() para análise mais detalhada se necessário.
                words = page.extract_words()
                
                logger.info(f"📄 Encontrados {len(words)} elementos de texto na página 1:")
                logger.info("=" * 60)
                
                for i, word in enumerate(words):
                    # Coordenadas do canto superior esquerdo (pdfplumber)
                    x, y = word['x0'], word['top'] 
                    texto = word['text']
                    # 💡 Nota: Coordenadas do pdfplumber (origem superior esq.) são diferentes do reportlab (origem inferior esq.). 
                    # Isso deve ser notado para evitar confusão.
                    logger.info(f"{i+1:2d}. '{texto}' → Coordenadas (pdfplumber): ({x:.1f}, {y:.1f})")
                
                logger.info("=" * 60)
                logger.info("💡 Use o método `encontrar_coordenadas_marcador` para visualizar e determinar X/Y.")
                
        except Exception as e:
            logger.error(f"❌ Erro ao analisar PDF: {e}")

    def _criar_overlay_pdf(self, nome_participante: str, x: float, y: float, centralizado=False, largura_area=300) -> BytesIO:
        """
        Cria o objeto BytesIO (overlay PDF) com o nome desenhado.
        💡 Melhoria: Centralização e desenho combinados em um único método.
        """
        packet = BytesIO()
        # 💡 Nota: reportlab usa a origem no canto inferior esquerdo
        can = canvas.Canvas(packet, pagesize=letter)
        fonte_nome = self._get_nome_fonte()
        
        can.setFont(fonte_nome, self.tamanho_fonte)
        can.setFillColorRGB(self.cor_fonte[0], self.cor_fonte[1], self.cor_fonte[2])
        
        x_final = x
        if centralizado:
            # Calcula a largura da string
            text_width = can.stringWidth(nome_participante, fonte_nome, self.tamanho_fonte)
            # Calcula o deslocamento para centralizar dentro da largura_area, começando em X
            x_final = x + (largura_area - text_width) / 2
        
        can.drawString(x_final, y, nome_participante)
        can.save()
        packet.seek(0)
        return packet

    def _merge_pdf(self, pdf_template: str, overlay_pdf_packet: BytesIO, nome_destino: str):
        """
        Faz o merge do overlay com o template PDF e salva o resultado.
        💡 Melhoria: Lógica de merge extraída e centralizada.
        """
        try:
            existing_pdf = PdfReader(pdf_template)
            overlay_pdf = PdfReader(overlay_pdf_packet)
            output = PdfWriter()

            if not existing_pdf.pages:
                raise ValueError("Template PDF não possui páginas.")

            page = existing_pdf.pages[0]
            page.merge_page(overlay_pdf.pages[0]) # Mescla a primeira página do overlay com a primeira do template
            output.add_page(page)

            with open(nome_destino, "wb") as f_out:
                output.write(f_out)
        
        except FileNotFoundError:
            raise FileNotFoundError(f"Template PDF não encontrado: {pdf_template}")
        except Exception as e:
            raise Exception(f"Erro durante o merge do PDF: {e}")

    def gerar_certificado_individual(self, pdf_template: str, nome_destino: str, nome_participante: str, x: float, y: float, centralizado=False, largura_area=300) -> bool:
        """
        Gera um certificado individual (usado internamente e para testes).
        💡 Melhoria: Usa o mesmo método privado, apenas mudando o flag 'centralizado'.
        """
        try:
            # 1. Cria o overlay
            overlay_packet = self._criar_overlay_pdf(
                nome_participante, x, y, centralizado=centralizado, largura_area=largura_area
            )
            
            # 2. Faz o merge e salva
            self._merge_pdf(pdf_template, overlay_packet, nome_destino)

            logger.info(f"✅ Certificado gerado: {nome_destino}")
            return True
            
        except Exception as e:
            # Captura exceções mais específicas da camada de merge
            logger.error(f"❌ Erro ao gerar certificado para '{nome_participante}': {e}")
            return False

    def _slugify_nome(self, nome: str) -> str:
        """
        Limpa o nome para usar como nome de arquivo (slugify).
        💡 Melhoria: Uso de regex para uma limpeza mais compacta.
        """
        nome_limpo = re.sub(CARACTERES_INVALIDOS_REGEX, '', nome)
        nome_limpo = nome_limpo.strip().replace(' ', '_')
        return nome_limpo

    def gerar_certificados_em_lote(self, arquivo_planilha: str, pdf_template: str, x: float, y: float, 
                                 coluna_nome='nome', pasta_saida='certificados', 
                                 centralizado=False, largura_area=300):
        """
        Gera certificados em lote. Toda a lógica de leitura de dados e loop é centralizada aqui.
        """
        # 1. Validações
        if not all(map(os.path.exists, [arquivo_planilha, pdf_template])):
            logger.error("❌ Um dos arquivos de entrada não foi encontrado.")
            return

        Path(pasta_saida).mkdir(exist_ok=True)
        
        try:
            # 2. Leitura de Planilha
            if arquivo_planilha.lower().endswith('.csv'):
                df = pd.read_csv(arquivo_planilha)
            elif arquivo_planilha.lower().endswith(('.xls', '.xlsx')):
                df = pd.read_excel(arquivo_planilha)
            else:
                 logger.error("❌ Formato de planilha não suportado. Use CSV ou Excel.")
                 return
            
            if coluna_nome not in df.columns:
                logger.error(f"❌ Coluna '{coluna_nome}' não encontrada. Disponíveis: {list(df.columns)}")
                return
            
            # 3. Preparação dos Dados
            nomes = df[coluna_nome].astype(str).str.strip().tolist()
            nomes = [n for n in nomes if n] # Remove vazios

            if not nomes:
                logger.error("❌ Nenhuma linha com nome válido encontrada na planilha.")
                return
                
            logger.info(f"📋 Processando {len(nomes)} nomes")
            logger.info(f"📍 Posição: X={x}, Y={y} (ReportLab)")
            logger.info(f"🎨 Fonte: {self.tamanho_fonte}pt, Centralizado: {centralizado}")

            # 4. Geração em Lote
            sucessos = 0
            for i, nome_str in enumerate(nomes, 1):
                nome_limpo = self._slugify_nome(nome_str)
                nome_arquivo = Path(pasta_saida) / f"certificado_{nome_limpo}.pdf"
                
                sucesso = self.gerar_certificado_individual(
                    pdf_template, str(nome_arquivo), nome_str, x, y, centralizado, largura_area
                )
                
                if sucesso:
                    sucessos += 1
                
                if i % 50 == 0 or i == len(nomes): # Loga em blocos ou no final
                    logger.info(f"📊 Progresso: {i}/{len(nomes)} - Sucessos: {sucessos}")
            
            logger.info(f"🎉 Concluído! {sucessos}/{len(nomes)} certificados gerados.")
            logger.info(f"📁 Salvos em: {os.path.abspath(pasta_saida)}")
            
        except Exception as e:
            logger.error(f"❌ Erro no processamento em lote: {e}")


# --- Funções de Uso e Exemplo (Separadas do código da classe) ---

def main():
    """Função principal de demonstração e descoberta de coordenadas."""
    
    # ⚠️ SUGESTÃO DE MELHORIA: Substitua 'template.pdf' pelo caminho do seu template
    TEMPLATE_PATH = "template.pdf"
    
    # PASSO 1: Analisar o PDF para encontrar coordenadas (Função Estática)
    print("🔍 ANALISANDO PDF PARA ENCONTRAR COORDENADAS...")
    GeradorCertificados.encontrar_coordenadas_marcador(TEMPLATE_PATH)
    
    print("\n" + "="*50)
    print("📝 INSTRUÇÕES DE USO APÓS ANÁLISE:")
    print("1. Encontre as coordenadas (X, Y - ReportLab) desejadas.")
    print("2. Edite e descomente a seção de GERAÇÃO ABAIXO (main_geracao).")
    print("3. Execute o `main_geracao()` no bloco `if __name__ == "__main__":`.")
    print("="*50)

def main_geracao():
    """Função para demonstrar a geração em lote."""
    # ⚠️ EDITE ESTAS CONFIGURAÇÕES COM AS SUAS COORDENADAS
    X_NOME = 300      # Coordenada X (horizontal) - ORIGEM INFERIOR ESQ. (ReportLab)
    Y_NOME = 450      # Coordenada Y (vertical) - ORIGEM INFERIOR ESQ. (ReportLab)
    LARGURA_AREA = 200 # Usado se `centralizado=True`

    gerador = GeradorCertificados(
        fonte_path='ITCBLKAD.TTF', 
        tamanho_fonte=28,
        cor_fonte=(0, 0, 0)
    )
    
    gerador.gerar_certificados_em_lote(
        arquivo_planilha="nomes.xlsx",
        pdf_template="template.pdf",
        x=X_NOME,
        y=Y_NOME,
        centralizado=True,
        largura_area=LARGURA_AREA,
        pasta_saida="certificados_finais"
    )

if __name__ == "__main__":
    # Primeiro, descubra as coordenadas:
    # main() 
    
    # Depois de ajustar as coordenadas em main_geracao():
    # main_geracao() 
    pass # Deixe 'pass' ou comente para evitar execução acidental.