import pandas as pd

# ---------- CSV ----------
csv_df = pd.read_csv('data-text.csv')
print("CSV:", csv_df.shape)
print(csv_df.head())
print()

# ---------- JSON ----------
json_df = pd.read_json('data-text.json')
print("JSON:", json_df.shape)
print(json_df.head())
print()

# ---------- XML ----------
# In this XML each <Observation> stores its fields as repeated tags like
# <Dim Category="YEAR" Code="1990"/>, so pandas cannot flatten it directly.
# This small XSLT stylesheet turns every <Observation> into one flat row
# (e.g. <YEAR>1990</YEAR>) that pd.read_xml can read.
xsl = b"""<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output method="xml" indent="yes"/>
  <xsl:template match="/">
    <rows>
      <xsl:for-each select="//Data/Observation">
        <row>
          <xsl:for-each select="Dim">
            <xsl:element name="{@Category}"><xsl:value-of select="@Code"/></xsl:element>
          </xsl:for-each>
          <NUMERIC><xsl:value-of select="Value/@Numeric"/></NUMERIC>
        </row>
      </xsl:for-each>
    </rows>
  </xsl:template>
</xsl:stylesheet>"""

xml_df = pd.read_xml('data-text.xml', stylesheet=xsl, parser='lxml')
print("XML:", xml_df.shape)
print(xml_df.head())
