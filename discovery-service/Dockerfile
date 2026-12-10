# Minimal image (rule R-K8-5): a Java 25 runtime plus the jar built by Maven (run `mvn package` first).
FROM eclipse-temurin:25-jre
WORKDIR /app
COPY target/*.jar app.jar
EXPOSE 8761
ENTRYPOINT ["java","-jar","/app/app.jar"]
