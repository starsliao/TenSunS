<template>
  <div>
    <br>
    <el-row :gutter="20">
      <el-col :span="12" :offset="6">
        <el-card shadow="always" style="text-align: center">
          Grafana 看板详情：
          <el-link href="https://grafana.com/grafana/dashboards/14191" target="_blank" type="primary">https://grafana.com/grafana/dashboards/14191</el-link><br><br>
          Grafana 看板ID：<strong>14191</strong>
        </el-card>
      </el-col>
    </el-row>
    <br>
    <el-row :gutter="20">
      <el-col :span="12" :offset="6">
        <el-card shadow="always" style="text-align: center">
          说明：Elasticsearch Exporter Quickstart Dashboard，基于 elasticsearch_exporter，包含集群健康、节点、JVM、索引等指标。<br><br>
          看板依赖 <strong>name</strong> 标签区分 ES 集群，请确保在【云ES列表】-【自定义实例】中为每个实例填写 Exporter 地址。
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

